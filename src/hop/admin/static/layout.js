'use strict';
const source = document.getElementById('layout-json');
const starters = JSON.parse(document.getElementById('starter-data').textContent);
const controls = document.getElementById('layout-controls');
const preview = document.getElementById('layout-preview');
const kind = document.getElementById('project-type');
const error = document.getElementById('layout-error');
let layout;
let pendingJson = false;
function element(tag, text, cls) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; }
function alertError(message) { error.textContent = message; error.hidden = !message; }
function synchronize() { source.value = JSON.stringify(layout, null, 2); pendingJson = false; drawPreview(); }
function tree(paths) {
  const root = new Map();
  for (const path of paths) { let node=root; for(const p of path.split('/')) { if(!node.has(p)) node.set(p,new Map()); node=node.get(p); } }
  const out=[]; function walk(node,indent='') { for(const [key,children] of [...node].sort((a,b)=>a[0].localeCompare(b[0]))) { out.push(indent+key+'/'); walk(children,indent+'  '); } } walk(root); return out.join('\n');
}
function drawPreview() {
  preview.replaceChildren();
  const patterns = element('div'); patterns.append(element('h3','Naming patterns'));
  patterns.append(element('pre',Object.entries(layout.patterns).filter(([,v])=>v).map(([k,v])=>k+' → '+v).join('\n'))); preview.append(patterns);
  for(const [group, paths] of Object.entries(layout.directories)) {
    const section=element('div'); section.append(element('h3',group.replaceAll('_',' ')));
    section.append(element('pre',tree(paths.filter(p=>!layout.disabled_directories.includes(group+':'+p))) || '(none enabled)')); preview.append(section);
  }
}
let helpId = 0;
function fieldHelp(input, parent, text) { const help=element('small',text,'field-help');help.id='field-help-'+(++helpId);input.setAttribute('aria-describedby',help.id);parent.append(help); }
const slugHelp='Start with a lowercase letter; use lowercase letters, digits, underscores or hyphens, up to 64 characters per name. No spaces or duplicates.';
const pathHelp='Relative path, up to 300 characters; letters, digits, spaces, underscores, hyphens and dots allowed. Use / between folders; no leading/trailing slash, empty, . or .. components, or backslashes.';
function inputField(parent, label, value, update, type='text', help='') {
  const wrapper=element('label',label), input=element('input'); input.type=type; input.value=value;
  input.addEventListener('change',()=>{update(type==='number'?Number(input.value):input.value); synchronize();}); wrapper.append(input); if(help)fieldHelp(input,wrapper,help); parent.append(wrapper); return input;
}
function render() {
  const openSections=new Set([...controls.querySelectorAll('details[open]')].map(d=>d.querySelector('summary').textContent));
  controls.replaceChildren();
  document.getElementById('template-label').textContent=layout.template_id+' · revision '+layout.template_revision;
  const identity=element('div',undefined,'grid'); inputField(identity,'Layout name',layout.name,v=>layout.name=v,'text','Required display name, up to 200 characters; spaces allowed. Example: Film — Studio Standard.'); inputField(identity,'Asset types (comma separated)',layout.asset_types.join(', '),v=>layout.asset_types=v.split(',').map(s=>s.trim()).filter(Boolean),'text',slugHelp+' Enter 1–100 comma-separated types. Example: chr, prp, set.'); for(const scope of ['asset','shot'])inputField(identity,scope.charAt(0).toUpperCase()+scope.slice(1)+' tasks (comma separated)',layout[scope+'_tasks'].join(', '),v=>layout[scope+'_tasks']=v.split(',').map(s=>s.trim()).filter(Boolean),'text',slugHelp+' Up to 100 allowed '+scope+' tasks; blank disables '+scope+' task creation. Example: '+(scope==='asset'?'model, rig, lookdev.':'animation, lighting, comp.')); controls.append(identity);
  const naming=element('details'); naming.open=true; naming.append(element('summary','Naming patterns & padding')); const grid=element('div',undefined,'grid');
  const patternHelp={asset:'Required placeholders: {asset_type}, {asset_code}, {asset_name}.',episode:'Required placeholder: {episode}.',sequence:layout.project_type==='film'?'Required placeholder: {sequence}.':'Required placeholder: {episode}; optional {sequence}.',shot:layout.project_type==='film'?'Required placeholders: {sequence}, {shot}.':'Required placeholders: {episode}, {sequence}, {shot}.',workspace:'Literal shared workspace path; no placeholders.',user_workspace:'Required placeholder: {username}.',task:'Relative to the shot. Required placeholder: {task}.',asset_task:'Relative to the asset. Required placeholder: {task}.'};
  for(const [key,value] of Object.entries(layout.patterns)) { if(key==='episode'&&layout.project_type==='film')continue; inputField(grid,(key==='task'?'shot task':key.replaceAll('_',' '))+' pattern',value,v=>layout.patterns[key]=v,'text',pathHelp+' '+patternHelp[key]+' No other placeholders. Example: '+starters[layout.project_type].patterns[key]+'.'); }
  for(const [key,value] of Object.entries(layout.padding)) {const input=inputField(grid,key+' padding',value,v=>layout.padding[key]=v,'number','Whole number from 1 to 12. Example: width 3 turns identifier 7 into 007. Longer identifiers are rejected, never truncated.');input.min=1;input.max=12;}
  naming.append(grid);controls.append(naming);
  for(const [group,paths] of Object.entries(layout.directories)) {
    const detail=element('details');detail.append(element('summary',group.charAt(0).toUpperCase()+group.slice(1).replaceAll('_',' ')+' directories'));
    detail.append(element('p',group==='render'?'Shared subtree mounted at rndr/ in workspaces and shots.':group==='textures'?'Shared subtree mounted at textures/ in modeling workspaces.':'Relative paths; uncheck a folder to disable it for this project.'));
    const list=element('div',undefined,'directory-list');
    for(const path of paths) {
      const row=element('div',undefined,'directory-row'), label=element('label'), check=element('input');check.type='checkbox';check.checked=!layout.disabled_directories.includes(group+':'+path);
      check.addEventListener('change',()=>{const key=group+':'+path;layout.disabled_directories=layout.disabled_directories.filter(p=>p!==key);if(!check.checked)layout.disabled_directories.push(key);synchronize();});label.append(check,document.createTextNode(path));check.title='Checked: include '+path+'. Unchecked: disable it; also disable listed children. Existing folders are not deleted.';row.append(label);
      const remove=element('button','Remove','text-button');remove.type='button';remove.setAttribute('aria-label','Remove '+group+' '+path);remove.addEventListener('click',()=>{layout.directories[group]=paths.filter(p=>p!==path);layout.disabled_directories=layout.disabled_directories.filter(p=>p!==group+':'+path);synchronize();render();});row.append(remove);list.append(row);
    }
    const addrow=element('div',undefined,'add-directory'), input=element('input');input.placeholder='Relative path, e.g. reference/images';input.setAttribute('aria-label','New '+group+' directory');const add=element('button','Add directory','secondary');add.type='button';add.addEventListener('click',()=>{const value=input.value.trim();if(!value)return;if(paths.includes(value)){alertError('That directory is already present.');return;}paths.push(value);alertError('');synchronize();render();});addrow.append(input,add);detail.append(list,addrow);fieldHelp(input,detail,pathHelp+' No placeholders. Up to 200 unique entries per group. Example: reference/images.');controls.append(detail);
  }
  const exports=element('details');exports.append(element('summary','Environment export mappings'));
  exports.append(element('p','Export existing enabled directories only. Applicable contexts run in order: project, selected workspace, shared workspace, episode, sequence, shot, asset task, shot task. Later matching rows override earlier rows. Task HIP_DIR and SCENES_DIR always point to the task root. Variables must end in _DIR; Houdini custom paths require Packages.'));
  const mappingList=element('div');
  layout.export_mappings.forEach((mapping,index)=>{
    const row=element('div',undefined,'grid');
    inputField(row,'Variable name',mapping.variable,v=>mapping.variable=v,'text','Uppercase letter first, then uppercase letters, digits or underscores; must end in _DIR, up to 100 characters. Example: REFERENCE_DIR. Identity names and Houdini configuration names are reserved.');
    inputField(row,'Relative directory',mapping.directory,v=>mapping.directory=v,'text','Use . alone for the context root. For a child directory: '+pathHelp+' No placeholders. Must be enabled in this context’s directory layout to export. Example: ref.');
    const label=element('label','Context'), select=element('select');
    for(const scope of ['project','selected_workspace','shared_workspace','episode','sequence','shot','asset_task','shot_task']) {const option=element('option',scope.replaceAll('_',' '));option.value=scope;select.append(option);}
    select.value=mapping.context;select.addEventListener('change',()=>{mapping.context=select.value;synchronize();});label.append(select);fieldHelp(select,label,'Choose the base for the relative directory. Example: . in shot task is the task root; ref in shot is the shot’s ref folder. Only contexts applicable to the request are used.');row.append(label);
    for(const [title,offset] of [['Move up',-1],['Move down',1]]) {const button=element('button',title,'secondary');button.type='button';button.disabled=index+offset<0||index+offset>=layout.export_mappings.length;button.addEventListener('click',()=>{const other=index+offset;[layout.export_mappings[index],layout.export_mappings[other]]=[layout.export_mappings[other],layout.export_mappings[index]];synchronize();render();});row.append(button);}
    const remove=element('button','Remove mapping','text-button');remove.type='button';remove.addEventListener('click',()=>{layout.export_mappings.splice(index,1);synchronize();render();});row.append(remove);mappingList.append(row);
  });
  const addMapping=element('button','Add export mapping','secondary');addMapping.type='button';addMapping.addEventListener('click',()=>{layout.export_mappings.push({variable:'',directory:'',context:'project'});synchronize();render();});
  exports.append(mappingList,addMapping);controls.append(exports);
  const settings=element('details');settings.append(element('summary','Literal environment settings'));
  settings.append(element('p','Values are used exactly as entered, including whitespace. No variable expansion, commands or scripts run. More specific contexts override parents; within a context, later rows win. Identity/directory exports, shell controls, PATH and Houdini configuration names are reserved.'));
  layout.environment_settings.forEach((setting,index)=>{
    const row=element('div',undefined,'grid');
    inputField(row,'Variable name',setting.variable,v=>setting.variable=v,'text','Uppercase letter first; then uppercase letters, digits or underscores, up to 100 characters. Example: REVIEW_MODE.');
    const label=element('label','Literal value'), value=element('textarea');value.rows=2;value.value=setting.value;
    value.addEventListener('change',()=>{setting.value=value.value;synchronize();});label.append(value);fieldHelp(value,label,'Up to 8,192 characters; empty values are allowed. Spaces and line breaks are preserved. Example: internal review. $NAME stays literal.');row.append(label);
    const scopeLabel=element('label','Context'), scope=element('select');
    for(const context of ['project','selected_workspace','shared_workspace','episode','sequence','shot','asset_task','shot_task']){const option=element('option',context.replaceAll('_',' '));option.value=context;scope.append(option);}
    scope.value=setting.context;scope.addEventListener('change',()=>{setting.context=scope.value;synchronize();});scopeLabel.append(scope);fieldHelp(scope,scopeLabel,'Choose when this setting applies. Example: project is inherited by all its contexts; shot task overrides its parents.');row.append(scopeLabel);
    for(const [title,offset] of [['Move up',-1],['Move down',1]]){const button=element('button',title,'secondary');button.type='button';button.disabled=index+offset<0||index+offset>=layout.environment_settings.length;button.addEventListener('click',()=>{const other=index+offset;[layout.environment_settings[index],layout.environment_settings[other]]=[layout.environment_settings[other],layout.environment_settings[index]];synchronize();render();});row.append(button);}
    const remove=element('button','Remove setting','text-button');remove.type='button';remove.addEventListener('click',()=>{layout.environment_settings.splice(index,1);synchronize();render();});row.append(remove);settings.append(row);
  });
  const addSetting=element('button','Add environment setting','secondary');addSetting.type='button';addSetting.addEventListener('click',()=>{layout.environment_settings.push({variable:'',value:'',context:'project'});synchronize();render();});settings.append(addSetting);controls.append(settings);
  for(const detail of controls.querySelectorAll('details'))if(openSections.has(detail.querySelector('summary').textContent))detail.open=true;
  drawPreview();
}
function parseSource() {
  try { const parsed=JSON.parse(source.value); if(!parsed.patterns||!parsed.padding||!parsed.directories||!Array.isArray(parsed.asset_types)||!(Array.isArray(parsed.tasks)||(Array.isArray(parsed.asset_tasks)&&Array.isArray(parsed.shot_tasks)))||!Array.isArray(parsed.disabled_directories))throw new Error('Missing layout fields.');layout=parsed;if(!('environment_settings' in layout))layout.environment_settings=[];if(!Array.isArray(layout.environment_settings))throw new Error('Environment settings must be a list.');if(!layout.patterns.asset_task)layout.patterns.asset_task='{task}';if('tasks' in layout){layout.shot_tasks=layout.tasks;layout.asset_tasks=[];delete layout.tasks;}if(!('export_mappings' in layout))layout.export_mappings=structuredClone(starters[kind.value].export_mappings);if(!Array.isArray(layout.export_mappings))throw new Error('Export mappings must be a list.');const extraGroups=['episode','sequence','asset_task','shot_task'];if(extraGroups.some(g=>!(g in layout.directories))){const supplied=new Set(layout.export_mappings.map(r=>r.context));layout.export_mappings.push(...structuredClone(starters[kind.value].export_mappings.filter(r=>['shot','asset_task','shot_task'].includes(r.context)&&!supplied.has(r.context))));for(const g of extraGroups)if(!(g in layout.directories))layout.directories[g]=[];}render();pendingJson=false;alertError('');return true; }
  catch(e){alertError('Layout JSON: '+e.message);return false;}
}
source.addEventListener('input',()=>pendingJson=true);
document.getElementById('apply-json').addEventListener('click',parseSource);
let previousType=kind.value;
kind.addEventListener('change',()=>{if(!confirm('Changing project type replaces this layout with the matching starting template. Continue?')){kind.value=previousType;return;}previousType=kind.value;layout=structuredClone(starters[kind.value]);synchronize();render();});
document.getElementById('reset-template').addEventListener('click',()=>{if(confirm('Replace this project’s layout customizations with the starting template?')){layout=structuredClone(starters[kind.value]);synchronize();render();}});
document.getElementById('project-form').addEventListener('submit',event=>{if(pendingJson&&!parseSource()){event.preventDefault();return;}synchronize();});
parseSource();
