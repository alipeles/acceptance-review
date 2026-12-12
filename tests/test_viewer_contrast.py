"""Text contrast in the run viewer (#465): no text below 4.5 to 1.

Reads the viewer's three style sheets as shipped. For every rule that sets a
text `color`, the contrast is measured against the rule's own background
when it sets a solid one, and otherwise against every light ground a text
can sit on (the page, a panel, a hovered row), the worst of them counting.
Rules for the dark top bar are measured against it. A colour with an alpha
is first laid over the background it is measured against.

`opacity` below 1 on anything that holds text fades the text with it, so a
rule that sets one is refused outright unless it is listed in NO_TEXT, the
rules that draw only lines and shapes.

This is a static check, not a rendering: it does not follow inheritance
through the page. It catches the usual way contrast regresses, a grey picked
too light, and the test names the rule that fails.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[1] / "src" / "acceptance" / "viewer" / "static"
SHEETS = ("app.css", "compare.css", "graph.css")
MINIMUM = 4.5

# Rules that set `opacity` but draw no text.
NO_TEXT = {".graph-edge.is-dim"}

# Selectors whose text sits on the top bar, which is `--ink`.
DARK_CONTEXTS = ("topbar",)


def _strip_comments(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


def _rules(css: str):
    """(selector, {property: value}) for every plain rule, media blocks opened."""
    css = _strip_comments(css)
    css = re.sub(r"@font-face\s*{[^}]*}", "", css)
    css = re.sub(r"@media[^{]*{((?:[^{}]*{[^}]*})*)\s*}", r"\1", css)
    for selector, body in re.findall(r"([^{}]+){([^}]*)}", css):
        declarations = {}
        for part in body.split(";"):
            if ":" in part:
                name, value = part.split(":", 1)
                declarations[name.strip().lower()] = value.strip()
        yield " ".join(selector.split()), declarations


def _variables() -> dict[str, str]:
    found: dict[str, str] = {}
    for sheet in SHEETS:
        for selector, declarations in _rules((STATIC / sheet).read_text()):
            if selector == ":root":
                found.update({k: v for k, v in declarations.items() if k.startswith("--")})
    return found


VARIABLES = _variables()


def _resolve(value: str) -> str:
    for _ in range(5):
        value = re.sub(r"var\((--[\w-]+)\)", lambda m: VARIABLES.get(m.group(1), m.group(0)), value)
    return value.strip()


def _colour(value: str) -> tuple[float, float, float, float] | None:
    """An RGBA colour from a hex or rgb(a) value, or None for anything else."""
    value = _resolve(value).lower()
    hex_match = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", value)
    if hex_match:
        digits = hex_match.group(1)
        if len(digits) == 3:
            digits = "".join(c * 2 for c in digits)
        return (*(int(digits[i : i + 2], 16) for i in (0, 2, 4)), 1.0)
    rgb_match = re.fullmatch(r"rgba?\(([^)]*)\)", value)
    if rgb_match:
        parts = [p.strip() for p in rgb_match.group(1).replace("/", ",").split(",")]
        alpha = float(parts[3]) if len(parts) > 3 else 1.0
        return (float(parts[0]), float(parts[1]), float(parts[2]), alpha)
    return None


def _over(top, bottom):
    alpha = top[3]
    return tuple(top[i] * alpha + bottom[i] * (1 - alpha) for i in range(3)) + (1.0,)


def _luminance(rgb) -> float:
    def channel(c: float) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(foreground, background) -> float:
    lighter, darker = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


LIGHT_GROUNDS = {name: _colour(f"var({name})") for name in ("--paper", "--ground", "--hover")}
DARK_GROUND = _colour("var(--ink)")


def _background(declarations):
    for name in ("background-color", "background"):
        if name in declarations:
            colour = _colour(declarations[name].split()[0]) if declarations[name] else None
            if colour is not None:
                return colour
    return None


def _single_selectors(sheet: str):
    """(one selector, declarations): a rule for `a, b` yields both."""
    for selector, declarations in _rules((STATIC / sheet).read_text()):
        for single in selector.split(","):
            yield single.strip(), declarations


def _backgrounds() -> dict[str, tuple]:
    """Every selector that sets a solid background, and that background."""
    found = {}
    for sheet in SHEETS:
        for selector, declarations in _single_selectors(sheet):
            own = _background(declarations)
            if own is not None and own[3] == 1.0:
                found[selector] = own
    return found


def _text_rules():
    for sheet in SHEETS:
        for selector, declarations in _single_selectors(sheet):
            if "color" in declarations:
                yield sheet, selector, declarations


def _classes(compound: str) -> set[str] | None:
    """The classes of a compound made only of classes (`.a.b`), else None."""
    if not re.fullmatch(r"(\.[\w-]+)+", compound):
        return None
    return set(compound[1:].split("."))


def _context_background(selector: str):
    """The solid background of the nearest ancestor the selector names, when
    a rule gives that ancestor one: in `.run-outcome.tone-fail .detail` the
    text sits on `.run-outcome.tone-fail`, which `.tone-fail` paints."""
    parts = selector.split(" ")
    backgrounds = _backgrounds()
    for end in range(len(parts) - 1, 0, -1):
        ancestor = " ".join(parts[:end])
        if ancestor in backgrounds:
            return ancestor, backgrounds[ancestor]
        named = _classes(parts[end - 1])
        if named is None:
            continue
        for painted, colour in backgrounds.items():
            classes = _classes(painted)
            if classes is not None and classes <= named:
                return painted, colour
    return None


def _measure(selector, declarations):
    """Every (ground name, ratio) the rule's text is measured at."""
    foreground = _colour(declarations["color"])
    if foreground is None:
        return []  # inherit, currentColor, transparent: no colour of its own
    own = _background(declarations)
    context = _context_background(selector)
    if own is not None and own[3] == 1.0:
        grounds = {"its own background": own}
    elif context is not None:
        grounds = {f"the background of {context[0]}": context[1]}
    elif any(context in selector for context in DARK_CONTEXTS):
        grounds = {"--ink (top bar)": DARK_GROUND}
    else:
        grounds = dict(LIGHT_GROUNDS)
        if own is not None:  # a translucent background, laid over each ground
            grounds = {f"{name} under its background": _over(own, g) for name, g in grounds.items()}
    return [(name, contrast(_over(foreground, ground), ground)) for name, ground in grounds.items()]


def test_the_style_sheets_are_read():
    rules = list(_text_rules())
    assert len(rules) > 50
    assert {"--ink", "--ink-3", "--paper"} <= set(VARIABLES)


def test_no_text_is_below_four_and_a_half_to_one():
    failing = []
    for sheet, selector, declarations in _text_rules():
        for ground, ratio in _measure(selector, declarations):
            if ratio < MINIMUM:
                failing.append(
                    f"{sheet} {selector}: {declarations['color']} on {ground} = {ratio:.2f}"
                )
    assert failing == []


def test_nothing_that_holds_text_is_faded_with_opacity():
    faded = []
    for sheet in SHEETS:
        for selector, declarations in _rules((STATIC / sheet).read_text()):
            value = declarations.get("opacity")
            if value is not None and float(value) < 1 and selector not in NO_TEXT:
                faded.append(f"{sheet} {selector}: opacity {value}")
    assert faded == []


@pytest.mark.parametrize(
    ("foreground", "background", "expected"),
    [("#000000", "#FFFFFF", 21.0), ("#FFFFFF", "#FFFFFF", 1.0), ("#767676", "#FFFFFF", 4.54)],
)
def test_the_ratio_is_the_wcag_one(foreground, background, expected):
    assert contrast(_colour(foreground), _colour(background)) == pytest.approx(expected, abs=0.01)


def test_a_grey_too_light_would_be_caught():
    ratios = _measure(".x", {"color": "var(--ink-4)"})
    assert min(ratio for _, ratio in ratios) < MINIMUM
