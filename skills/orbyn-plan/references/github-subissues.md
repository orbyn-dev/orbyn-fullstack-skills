# Track a multi-PR plan with GitHub sub-issues

Use a GitHub Tracking Issue with native Sub-issues only when the user explicitly
asks to track a multi-PR plan on GitHub. Keep planning internal or in the
existing [task record](../../orbyn-workflow/references/task-record.md) when a
local plan suffices; never auto-file issues unprompted.

Before filing, search for the same initiative and deliverables, including closed
work. Reuse matching issues. Follow the [planning branch](planning-branch.md)
method to link the plan, parent, child and handoff in both directions.

## Structure

Create one parent tracking issue and one native child sub-issue per coherent
deliverable slice:

- **Parent tracking issue:** states the overall goal, delivery contract (how
  slices land and what closes the initiative), and compatibility or safety
  invariants every slice must preserve.
- **Child sub-issues:** one per deliverable slice, stating the slice scope,
  owned files/surfaces, and observable acceptance criteria. Set native issue
  metadata where the target repository configures it: `Type` (for example
  Feature, Task, or Bug), `Priority`, and `Milestone`.

## Dependency DAG (`Relationships`)

Model real ordering constraints with native `blocked by` / `blocking`
relationships instead of forcing unrelated slices into a deep linear PR stack:

- Add a `blocked by` edge only when slice B genuinely requires slice A to land
  first (shared contract, schema, or conflicting edits).
- Leads and workers query open sub-issues whose `blocked by` dependencies are
  all closed and branch independent slices directly off the default branch in
  parallel ([stacked PR topology](../../orbyn-workflow/references/pr-stacks.md#map-a-sub-issue-dag-to-branches-or-stacks)).

## `gh api` recipes

### Attach and list native sub-issues (REST)

`sub_issue_id` is the child issue's **numeric database `id`**, not its issue
`number`, and must be sent as a JSON integer (`-F`, not `-f`).

```sh
# 1. Fetch the child issue's numeric database ID (not its issue number).
SUB_ID=$(gh api "repos/{owner}/{repo}/issues/<child_number>" --jq '.id')

# 2. Attach the child sub-issue to the parent tracking issue.
gh api "repos/{owner}/{repo}/issues/<parent_number>/sub_issues" \
  -X POST -F sub_issue_id="$SUB_ID"

# 3. List current sub-issues on the parent tracking issue.
gh api "repos/{owner}/{repo}/issues/<parent_number>/sub_issues" \
  --jq '.[] | {number, state, title}'
```

### Link and query `blocked by` edges (GraphQL)

GraphQL relationship mutations and queries use global node IDs (`id`), not
issue numbers or REST numeric IDs.

```sh
# Fetch global node IDs for the child and its blocker.
CHILD_NODE=$(gh api "repos/{owner}/{repo}/issues/<child_number>" --jq '.node_id')
BLOCKER_NODE=$(gh api "repos/{owner}/{repo}/issues/<blocker_number>" --jq '.node_id')

# Record that <child_number> is blocked by <blocker_number>.
gh api graphql -f query='
  mutation($issueId: ID!, $blockerId: ID!) {
    addBlockedBy(input: { issueId: $issueId, blockingIssueId: $blockerId }) {
      issue { number }
      blockingIssue { number }
    }
  }' -f issueId="$CHILD_NODE" -f blockerId="$BLOCKER_NODE"
```

Query sub-issue progress and find open, unblocked slices (where every
`blockedBy` node is `CLOSED`, or `blockedBy.nodes` is empty):

```sh
gh api graphql -f query='
  query($owner: String!, $repo: String!, $parent: Int!) {
    repository(owner: $owner, name: $repo) {
      issue(number: $parent) {
        subIssuesSummary { completed total percentCompleted }
        subIssues(first: 50) {
          nodes {
            number
            title
            state
            blockedBy(first: 20) { nodes { number state } }
          }
        }
      }
    }
  }' -F owner="{owner}" -F repo="{repo}" -F parent=10
```

## Scoped PR linkage

Each slice PR includes `Closes #<child>` in its body—**never**
`Closes #<parent>`—so merging a slice closes only its child sub-issue, updates
the parent's `k / N` progress bar and `Development` panel automatically, and
unblocks downstream slices. Close the parent tracking issue only after every
slice and final end-to-end verification pass.
