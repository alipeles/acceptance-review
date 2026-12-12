# Task

In the run viewer's Graph tab, the bottom panel that opens when a box is
selected must show the full text of whatever it describes. Boxes in the graph
may keep their shortened labels, cut to fit and ending in "…", but the panel
must never show such a shortened label where the full text is available: not
as the panel's heading, and not in any list inside the panel, such as the list
of an obligation's folded defects. This applies to task-text sentences,
claims, defects, and the reasons recorded for each unit-classification
decision.

Where the panel's body already shows the full text, its heading should name
the item (for example by its id) rather than repeat the text.

## Context

Graph box labels are cut to 60 characters. The panel currently reuses those
labels as its heading, and lists folded defects by their label, so a folded
defect's full description appears nowhere in the panel.

## Scope exclusions

- The labels drawn inside the graph's boxes are unchanged.
- Other screens of the viewer are unchanged.
