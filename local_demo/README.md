# KGE local demo

This Windows demo starts with two approved fabricated repositories and an empty knowledge workspace. It creates a local browser run and publishes a cited conditional link. Keep the launch terminal open until you finish.

The freshness edition ships [a second walkthrough](FRESHNESS.md) for the governed refresh and published comparison. Follow it after the first publication.

## Start and pair

1. Extract the complete ZIP into a short local path such as `C:\k`.
2. Install Python 3.11 or newer, Git for Windows 2.29 or newer on PATH, and Microsoft Edge. Open PowerShell in the extracted folder.
3. Run `.\Start-Demo.ps1`. If a prerequisite check stops the launcher, fix the named prerequisite and rerun the same command.
4. When the roles are listed, type `operator` in the launcher. Open its local URL in Edge and enter the one-use code within two minutes. Request and pair each other role when you reach its handoff. Use the existing tab when returning to a paired role.

Use each role's own URL and code. Keep codes in the local launch terminal and out of screenshots, transcripts, chat and saved walkthroughs. A handoff needs only the next role and run ID.

## Follow one run

1. **Operator.** At **Start a run**, choose the approved pair and enter **Trace one volume lookup.** Select **Review scope** and check the objective, both pins and approval status. Select **Create run** once. When **Run created** appears, choose **Check readiness**, inspect the plan and select **Prepare native candidate**.
2. **Native reviewer.** Refresh your own paired page. Check **Acting as Native reviewer**, the run ID, the exact occurrence, review digest, mapped provider and evidence. Select **Approve native selection**.
3. **Operator.** Return to the same run. Select **Advance this repository job** once for each eligible job, checking its repository, pin and plan each time. Wait for the first job to complete before confirming the second. A staged proposal goes to the knowledge reviewer.
4. **Knowledge reviewer.** In your own view, choose **Review staged proposal**, check the proposal, digest and reviewed base, then select **Approve knowledge proposal**. The confirmed approval is the publisher handoff.
5. **Publisher.** Confirm the proposal and reviewed base, then choose **Activate approved proposal**. After **Published**, hand off to the reader.
6. **Reader.** Confirm the same run and revision. Use **From caller** and **From handler** and open **Inspect conditional binding evidence** to see the three citations. **Run history** shows the confirmed roles and progress. **Copy finding** and **Download finding** export the cited result. Edge uses its configured download folder.

## Recover and stop

If creation or an action is unconfirmed, choose **Refresh status** and check the last confirmed state. Stop at a withheld scope or unresolved action. Looking up a role again keeps its launcher and does not renew the code. If a code or session is unavailable, type `restart <role>` in the launch terminal, then open the new URL and pair with the new code. This replaces only that role's launcher and preserves the current run.

After the browser has finished its current action, type `quit` in the terminal. This stops the local listeners started by the demo. Close their Edge tabs. The launcher prints the fresh run folder under your temporary directory. Keep it if you need the result or delete that exact folder when the demo is closed. A new launch starts fresh.

The demo uses installed Windows tools and writes its repositories, credentials' digests and run state into that temporary folder. Python packages, Node and a developer checkout are unnecessary for the operator.
