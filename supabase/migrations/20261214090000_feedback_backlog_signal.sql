-- Feedback backlog signal for the ops watchdog.
--
-- Learner reports land in public.swsi_feedback_reports, which the public
-- cannot read (it holds free text and optional contact details). Nothing
-- told the maintainer a report had arrived. This function exposes only how
-- many reports are still pending and when they were sent: no text, contact,
-- client hash, user agent or ids. scripts/feedback_backlog_watch.py reads it
-- with the website's publishable key and fails the scheduled job (GitHub then
-- emails the owner) when a new report arrives or one waits too long.
create or replace function public.swsi_feedback_backlog()
returns jsonb
language sql
stable
security definer
set search_path = public
as $$
  select jsonb_build_object(
    'pending', count(*),
    'pending_created_at', coalesce(
      (select jsonb_agg(created_at order by created_at)
         from (select created_at from public.swsi_feedback_reports
                where status = 'pending' order by created_at limit 200) recent),
      '[]'::jsonb),
    'checked_at', now()
  )
  from public.swsi_feedback_reports
  where status = 'pending';
$$;

revoke all on function public.swsi_feedback_backlog() from public;
grant execute on function public.swsi_feedback_backlog() to anon, authenticated;

comment on function public.swsi_feedback_backlog() is
  'Read-only backlog signal for the ops watchdog: pending count and send times only, no report content.';
