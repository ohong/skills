---
name: billing-audit
description: Audit Vercel and Supabase bills across hobby projects. Trace charges to each project and rank savings by monthly impact and risk.
---

# Billing Audit

Review every Vercel team and Supabase organization. Compare each project's
cost with its traffic, active users and revenue. Mark missing revenue as unknown.

Keep the audit read-only. Get explicit approval for the exact target before any
billing change, plan switch, project pause or data deletion. Follow each project's
normal branch and pull request process for code changes.

Check current [Vercel pricing](https://vercel.com/pricing) and
[Supabase pricing and limits](https://supabase.com/pricing) on every run.
If mail is connected, search for both providers' invoices and receipts.
Reconcile the last full billing cycle separately from current usage to date.

## Trace the Vercel bill

Use Vercel MCP or `vercel` to list teams, members, projects, drains and integration
configurations. Match Neon, Turso and Upstash Marketplace stores to the projects
using them. Count their charges once, through Vercel.

Run `bunx vercel@latest --scope <team> billing usage --json` per team. Repeat with
`--group-by project`. For a closed cycle, pass matching `--since` and `--until`
dates to both. Skip MCP's `list_billing_charges`. It can fail on responses over
4 MB even for two-week ranges.

- Count paid seats only. Pending access requests are free. Unattributed charges
  are usually the seat and team-level CI. Check against the invoice.
- Check billable drains, Web Analytics events, ISR writes, Fluid CPU, Fast Origin
  Transfer, build and CI CPU minutes, and provisioned memory per project.
- Aim to keep eligible usage within Pro's monthly team credit, worth one seat.
- Recommend Hobby only after verifying every project on the team is
  non-commercial. One project taking payments rules out a downgrade.

## Size the Supabase projects

Use the signed-in CLI for inventory. Supabase MCP may see just one organization.

```sh
supabase orgs list
supabase projects list
```

Never extract the CLI token from macOS Keychain or another credential store to
call the Management API. Fill plan and compute gaps from invoices or ask the user.
An “is going to be paused” notice means the project was on Free when Supabase sent it.

For each Pro organization, add the base fee, all projects' compute and any
extras. Subtract the included credit once, up to the compute total. A second
active project typically adds the monthly cost of one Micro instance.

Run this read-only query on each active project with access to all rows.

```sql
select pg_database_size(current_database()) as database_bytes,
       (select case when count(*) = count(metadata->>'size')
                    then coalesce(sum((metadata->>'size')::bigint), 0) end
          from storage.objects) as storage_bytes,
       count(*) as auth_users,
       count(*) filter (where last_sign_in_at >= now() - interval '30 days'
         or id in (select user_id from auth.sessions
                    where refreshed_at >= now() - interval '30 days')) as active_30d
from auth.users;
```

Treat null sizes or restricted results as unknown. The 30-day estimate can
miss expired sessions. Check billed monthly active users too.

Compare each project with current Free limits and shared quotas. For each
proposed move, report the account's active Free project cap and remaining slots.
Flag the loss of daily backups and the risk of automatic pauses after inactivity.

## Rank the savings

- Consider dropping or sampling Web Analytics, lengthening ISR `revalidate`
  windows, cutting redundant builds and CI runs, and removing unused drains.
- Consider moving small Supabase projects to Free or pausing idle ones.
  Only Free projects can pause, so count any saving from the move just once.
- Check dependencies before proposing deletion of idle Marketplace stores
  or dead projects. Treat deletion as irreversible.

Recalculate the bill after credits for each change. Cutting usage already
covered by credit saves nothing this month. Avoid counting overlapping cuts twice.

Return a short Markdown report with current spend by service and plan, cost
drivers per project and anything you couldn't verify. Rank concrete changes
by savings and risk. Show each change's estimated monthly saving, risk and
whether it can be undone. Ask the user which changes to apply.
