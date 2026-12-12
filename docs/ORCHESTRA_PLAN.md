# Orchestra and Paper Plane reliability

## 1. Route tasks to project teams

The Orchestra workspace stores named teams per project. Each team records its
purpose, task keywords, planner, developer, reviewer, and verifier. The Hub
owns task management and feedback delivery.

Task submission selects an explicitly addressed team, a unique keyword match,
or the selected project's default. Team purpose travels with the task. An
equally strong match asks for an explicit team address. Existing direct task
assignments remain available. The built-in Orchestra skill documents this
policy. Team routing and allowed destinations are enforced by the workbench.

## 2. Keep exact mailboxes reachable

Cooperative mailboxes have a five-minute lease. A live stdio MCP connection
checks its own opened mailboxes every 30 seconds and renews a lease when it
has 90 seconds or less remaining. The Hub maintains its own workflow return
mailboxes. Closed connections allow their leases to expire. Reconnecting a
client must open its exact mailbox again. A heartbeat consumes no model turn
and does not wake a chat or confirm a receipt.

The existing native outbox and cooperative store retain the original operation
ID and reply link. Once the run binds a stage to a destination, it waits for
that destination. For native sends with uncertain delivery, check the original
receipt before retrying.

## 3. Verify shared review access and free accounts

The Hub pins the checkpoint files when the developer reports a ready
Orchestra stage. The assigned reviewer or verifier can list those files
and read UTF-8 content through `read_review_snapshot`. Other project files
are outside the snapshot. Clients that need binaries, additional files,
or test execution still need direct access to the same project folder.
The existing revision check prevents approval after the working files change.

Test access from each real client's account. Record receive, active pickup,
review access, and linked reply as separate checks. Qualify free-tier accounts
based on actual included quota and available tools. Live qualification and
quota-aware role selection remain open.

## 4. Verify a full run on the installed app

Run Plan, Develop, Review, Fix, and Verify on a test project. Record both
directions of each advertised route, the exact receipt and reply IDs, the
reviewed file revision, and a visible folding and flight animation. Restart
the Hub after dispatch, disconnect an agent through expiry, and deny a review
folder grant. The workflow must resume at the recorded stage, preserve
ownership, and avoid duplicate or misrouted work.

Source and isolated test results are recorded in [Checkpoints](CHECKPOINTS.md).
Native app installation and real-provider acceptance are separate steps.
