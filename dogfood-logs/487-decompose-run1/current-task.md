# Task

Add a Graph tab to the run viewer's Run screen, beside the timeline, at its own URL. It draws one run from `GET /api/runs/<id>/graph` in five fixed columns, left to right: task text, claims, obligations, defects and tests, with each node joined to the next by a curved line. The screen computes positions and nothing else, so the same run always draws the same picture.

Each obligation status has a colour, a second cue that survives greyscale, and words on the node: supported is plain white, weak evidence is amber and hatched, not addressed is solid red, and needs a person or undecided has a dashed outline and is never drawn amber, red or supported. A defect is drawn caught (plain) or surviving (amber). The lines from a shortfall back through its claims to the task text take the shortfall's colour, with red winning over amber and amber over dashed, and the line from an obligation to a surviving defect is amber.

Each node shows one line of content and one line of status or location, cut with an ellipsis; obligation ids and test names are in the mono face.

A detail panel is fixed to the bottom of the window. Hovering or focusing a node shows its kind, its full text and a few facts. Clicking pins the node: the panel keeps it and everything not upstream or downstream of it is dimmed; clicking again lets go. The panel carries one link to the screen with the full story: an obligation to its Obligation screen, a claim or piece of task text to the Stage screen of the step that produced it, and a defect or test to the call that judged the pair.

Tests that catch no defect are drawn as up to three grouped nodes at the foot of the Tests column, with no lines: tests judged but catching nothing (plain), tests set aside (dashed), and tests never judged against any defect (dashed). Each is labelled with its count; hovering or pinning it lists its tests in the panel, with each set-aside test's reason, and its link goes to the Stage screen of the step that produced the list. The Tests column heading states how many tests were found and how many catch a defect.

The graph scrolls sideways inside its own box when it is wider than the window. Every node can be reached and read with the keyboard alone. A `decompose` run draws the first three columns and says the other two do not apply.

## Constraints

- Plain SVG and DOM, with no graph library and nothing fetched from another host.
- The formatting lives in a module with no DOM, tested under Node like the other screens.

## Scope exclusions

- Unhiding the steps between two columns.
- Unrequested changes.
