'use strict';
const kind = document.getElementById('creation-kind');
const choices = JSON.parse(document.getElementById('structure-choices').textContent);
const taskLists = JSON.parse(document.getElementById('task-lists').textContent);
const taskChoice = document.getElementById('task-choice');
const padding = JSON.parse(document.getElementById('identifier-padding').textContent);
const episode = document.querySelector('[name="episode"]');
const sequence = document.getElementById('sequence-choice');
const shot = document.getElementById('shot-choice');
function normalized(value, key) { return /^[0-9]+$/.test(value) ? value.padStart(padding[key], '0') : value; }
function selected(key) {
  const select = document.getElementById(key+'-choice');
  return select.value === '__new__' ? document.querySelector('[data-identifier="'+key+'"] input').value : select.value;
}
function populate(key, options, initial=false) {
  const select = document.getElementById(key+'-choice');
  const group = select.closest('[data-identifier]');
  const input = group.querySelector('input');
  const old = initial ? select.dataset.current : selected(key);
  const wasNew = !initial && select.value === '__new__';
  const allowNew = kind.value !== 'shot_task';
  select.replaceChildren(new Option(options.length ? 'Select existing '+key : 'No existing '+key+'s', ''));
  for (const value of [...new Set(options)].sort()) select.add(new Option(value, value));
  if (allowNew) select.add(new Option('New '+key+'…', '__new__'));
  const canonical = normalized(old, key);
  if (options.includes(canonical) && !wasNew) select.value = canonical;
  else if (allowNew && (wasNew || (initial && old))) {select.value='__new__';input.value=old;}
  toggle(key);
}
function toggle(key) {
  const select = document.getElementById(key+'-choice');
  const group = select.closest('[data-identifier]');
  const input = group.querySelector('input');
  const isNew = select.value === '__new__';
  group.querySelector('.new-identifier').hidden = !isNew;
  select.disabled = group.hidden;
  select.required = !group.hidden;
  // Only the chosen control submits the actual identifier.
  select.name = isNew ? '' : key;
  input.disabled = group.hidden || !isNew;
  input.required = !input.disabled;
}
function refreshShots(initial=false) {
  const ep = episode ? normalized(episode.value, 'episode') : '';
  const seq = normalized(selected('sequence'), 'sequence');
  populate('shot', choices.shots.filter(r=>(r.episode||'')===ep && r.sequence===seq).map(r=>r.shot), initial);
}
function refresh(initial=false) {
  const ep = episode ? normalized(episode.value, 'episode') : '';
  populate('sequence', choices.sequences.filter(r=>r.episode===ep).map(r=>r.sequence), initial);
  refreshShots(initial);
}
function update(initial=false) {
  for (const group of document.querySelectorAll('[data-kinds]')) {
    const visible = group.dataset.kinds.split(' ').includes(kind.value);
    group.hidden = !visible;
    for (const input of group.querySelectorAll('input,select')) {input.disabled=!visible;input.required=visible;}
  }
  refresh(initial);
  const scope=kind.value==='asset_task'?'asset':'shot';
  const previous=initial?taskChoice.dataset.current:taskChoice.value;
  taskChoice.replaceChildren(new Option('Select configured '+scope+' task',''));
  for(const task of taskLists[scope])taskChoice.add(new Option(task,task));
  if(taskLists[scope].includes(previous))taskChoice.value=previous;
  document.getElementById('task-help').textContent=taskLists[scope].length?'Choose an allowed '+scope+' task. Example: '+taskLists[scope][0]+'. Task directories are empty by default; configured subdirectories are included in the preview.':'No '+scope+' tasks configured. Add allowed names in the project layout first.';
  document.getElementById('creation-help').textContent = kind.value === 'workspace' ? 'The asset shared workspace must already exist. Select an active HOP user.' : kind.value === 'shot_task' ? 'Select an existing sequence and shot. Task directories are empty by default; configured subdirectories are included in the preview.' : kind.value === 'asset_task' ? 'The asset must already exist. Select an allowed asset task; its directory uses the configured asset-task layout.' : kind.value === 'asset' ? 'Creates the asset and its shared workspace. Asset numbers are never allocated automatically.' : 'Create the scaffold before production entities. Existing choices come from the saved layout. New episode/sequence parents are included in the preview; default episodic sequence numbers are discovered from shot folders. Reload to refresh the lists.';
}
kind.addEventListener('change', ()=>update());
if (episode) episode.addEventListener('input', ()=>refresh());
sequence.addEventListener('change', ()=>{toggle('sequence');refreshShots();});
shot.addEventListener('change', ()=>toggle('shot'));
document.querySelector('[data-identifier="sequence"] input').addEventListener('input', ()=>refreshShots());
update(true);
