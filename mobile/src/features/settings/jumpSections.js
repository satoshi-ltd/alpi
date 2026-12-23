import { attentionItems } from '../../../../common/attention.mjs';
import { SETTINGS_SECTIONS } from '../../../../common/settingsMap.mjs';

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

export function summaryRows(att) {
  const jobs = attentionItems(att, 'schedule').length;
  const files = attentionItems(att, 'memory').length;
  const skills = attentionItems(att, 'skills').length;
  return [
    jobs ? { id: 'schedule', text: `${plural(jobs, 'job', 'jobs')} failed`, section: 'abilities', label: 'Schedule' } : null,
    files ? { id: 'memory', text: `${plural(files, 'memory file', 'memory files')} at or over ${files === 1 ? 'its' : 'their'} limit`, section: 'abilities', label: 'Memories' } : null,
    skills ? { id: 'skills', text: `${plural(skills, 'skill', 'skills')} to fix`, section: 'abilities', label: 'Skills' } : null,
  ].filter(Boolean);
}

export function sectionAt(offsets, scrollY, slack = 12) {
  let current = SETTINGS_SECTIONS[0].id;
  for (const { id } of SETTINGS_SECTIONS) {
    const y = offsets[id];
    if (typeof y === 'number' && y <= scrollY + slack) current = id;
  }
  return current;
}
