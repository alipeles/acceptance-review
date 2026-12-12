# Task

The run viewer's Graph tab draws one run in five columns: task text, claims,
obligations, defects and tests. The steps that turned each column into the next
are hidden. Let the owner unhide them.

Each gap between two columns gets a button saying how many steps are hidden
there. Pressing it inserts one column per step between the two columns, and
pressing it again removes them. The steps are:

- between task text and claims, unit classification: one node per piece of
  task text with its decision and reason, with the background pieces grouped
  into one node;
- between claims and obligations, synthesis (one node per draft obligation,
  joined to the claims it cites) and obligation linking (one node per
  obligation it kept, joined to the drafts it came from, so that a merge is two
  lines meeting at one node, marked as a merge);
- between obligations and defects, only defect enumeration, whose output is the
  defects column itself, so there is nothing to insert and the detail panel
  says so;
- between defects and tests, test discovery, the sandboxed test runs and the
  judgement of each test against each defect.

A step's nodes are tinted so they read as intermediate, and a step column's
heading links to that step's Stage screen. Hover, pin and the coloured path
back to the task text carry through the inserted columns. Each step column's
nodes come from that step's saved output for the run, through the run's graph
API.

With every gap closed the screen is unchanged. Opening or closing a gap does
not move the columns to its left. A gap's open or closed state is kept in the
URL, so an opened view can be linked and reloaded. A `decompose` run offers the
first two gaps only.

## Constraints

- Plain SVG and DOM, with no graph library and nothing fetched from another
  host.

## Scope exclusions

- Unrequested changes are not drawn.
