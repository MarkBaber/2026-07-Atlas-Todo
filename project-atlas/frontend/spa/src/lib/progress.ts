/** Percent 0..100, same rule as backend/core/progress.py: override wins, archived tasks are not counted.
 *  null while the tasks are still loading. */
export function progressFor(
  project: { progress_override?: number | null },
  tasks: { status: string }[] | undefined,
): number | null {
  if (project.progress_override !== null && project.progress_override !== undefined) return Number(project.progress_override);
  if (!tasks) return null;
  const live = tasks.filter((t) => t.status !== 'archived');
  if (live.length === 0) return 0;
  const done = live.filter((t) => t.status === 'done').length;
  return Math.round((10000 * done) / live.length) / 100;
}
