'use strict';
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  if (cls) n.className = cls;
  return n;
};
const paths = {
  folder:'M3 5h7l2 3h9v12H3zM3 11h18',
  spark:'M12 3l2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2zM19 2v4m-2-2h4',
  script:'M5 3h10l4 4v14H5zM9 8h3m-3 4h6m-6 4h6',
  copy:'M8 8h12v13H8zM4 16V3h12', plus:'M12 5v14M5 12h14',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',close:'m6 6 12 12M18 6 6 18',
  prev:'M5 5v14M19 5 8 12l11 7z',next:'M19 5v14M5 5l11 7-11 7z',
  play:'M6 4l13 8-13 8z',pause:'M6 4h4v16H6zM14 4h4v16h-4z',
  repeat:'M4 10V7h15l-3-3m3 3-3 3M20 14v3H5l3 3m-3-3 3-3',
  sound:'M3 9h4l5-4v14l-5-4H3zM16 8q4 4 0 8m3-11q7 7 0 14',
  mute:'M3 9h4l5-4v14l-5-4H3zM16 9l6 6m0-6-6 6',
  expand:'M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5',
  layers:'M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5',
  pen:'m4 16 13-13 4 4-13 13-5 1zM14 6l4 4',
  image:'M3 4h18v16H3zM3 16l5-5 4 4 3-3 6 6M16 8h.5'
};
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  const path = document.createElementNS(svg.namespaceURI, 'path');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('aria-hidden','true');
  svg.setAttribute('class','icon');
  path.setAttribute('d',paths[name]);
  path.setAttribute('stroke','currentColor');
  path.setAttribute('stroke-width','1.7');
  path.setAttribute('stroke-linejoin','round');
  path.setAttribute('stroke-linecap','round');
  path.setAttribute('fill',['play','pause'].includes(name)?'currentColor':'none');
  svg.append(path);
  return svg;
}
for(const b of document.querySelectorAll('[data-icon]')){
  b.prepend(icon(b.dataset.icon));
  if(b.ariaLabel)b.title=b.ariaLabel;
}
for(const b of document.querySelectorAll('.close'))b.onclick=()=>b.closest('dialog').close();
function buttonIcon(id,name,label){
  $(id).replaceChildren(icon(name));
  $(id).title=label;
  $(id).setAttribute('aria-label',label);
}
function note(text,error=false){$('notify').textContent=text;$('notify').className=error?'error':''}
const enc=file=>new Promise((ok,no)=>{
  const r=new FileReader();
  r.onload=()=>ok(r.result.split(',')[1]);
  r.onerror=()=>no(Error('Could not read the file.'));
  r.readAsDataURL(file);
});
let tag='';
async function req(path,data){
  const state=path==='/state';
  const r=await fetch(path,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:
    {headers:state && tag?{'If-None-Match':tag}:{}});
  if(r.status===304)return null;
  const v=await r.json();
  if(!r.ok)throw Error(v.error||'The server did not respond.');
  if(state)tag=r.headers.get('ETag')||'';
  return v;
}
let mode='prompt', jobs=[], library=[], selected='', current=null;
const rates={script:8,prompt:12}, chosen={script:new Set(),prompt:new Set()};
const fps=()=>rates[mode];
const pressed=(elem,value)=>elem.setAttribute('aria-pressed',String(value));
function changeMode(name){
  mode=name;
  const script=name==='script';
  pressed($('scriptTab'),script);pressed($('promptTab'),!script);
  $('scriptBox').hidden=!script;$('promptBox').hidden=script;
  $('produce').replaceChildren(icon('spark'),script?'Generate all':'Generate clip');
  if(!script)$('voicePreview').pause();
  else if($('voice').value==='ai33'&&!voicePage&&!voiceSeq)catalog();
  note('');estimate();showRefs();
}
$('scriptTab').onclick=()=>changeMode('script');
$('promptTab').onclick=()=>changeMode('prompt');
for(const b of $('fps').children)b.onclick=()=>{rates[mode]=+b.dataset.fps;estimate()};
function clipTime(){
  if($('auto').value==='custom')return Number($('duration').value);
  const units=$('prompt').value.trim().split(/[.!?;\n]+/).filter(v=>v.trim());
  return Math.min(20,Math.max(3,units.length*2));
}
function estimate(){
  for(const b of $('fps').children)pressed(b,+b.dataset.fps===fps());
  $('fill').hidden=mode!=='prompt'||current?.mode!=='prompt';
  const t=clipTime(),n=Math.max(1,Math.round(t*fps()));
  $('reviewLine').hidden=mode!=='prompt'||n<5;
  if(mode==='script'){
    $('estimate').textContent='Duration and pose count follow the audio · MP4';
    return;
  }
  const count=n>9||($('review').checked&&n>=5)?Math.min(9,Math.max(4,1+Math.ceil((n-1)/10))):0;
  let calls=1;
  for(let i=1;i<count;i++){
    const pos=k=>Math.round(k*(n-1)/(count-1));
    calls+=Math.ceil((pos(i)-pos(i-1)-1)/9);
  }
  $('estimate').textContent=t>=.125&&t<=600?
    Number((n/fps()).toFixed(2)).toLocaleString('en')+' s · '+n+' frames · '+($('adaptive').checked?'up to ':'')+(calls+Number($('autoRepair').checked))+' image requests':
    'Choose a duration between 0.125 and 600 seconds.';
}
$('auto').onchange=()=>{$('durationBox').hidden=$('auto').value!=='custom';estimate()};
for(const id of ['duration','review','prompt','adaptive','autoRepair'])$(id).addEventListener('input',estimate);
$('fill').onclick=()=>{
  if(!current||current.mode!=='prompt')return;
  if($('prompt').value.trim()&&!confirm('Replace the current prompt and settings with those of the selected clip?'))return;
  $('prompt').value=current.text;
  rates.prompt=current.fps;
  $('auto').value='custom';
  $('duration').value=Math.max(.125,Number((current.scenes[0].frames/current.fps).toFixed(3)));
  $('review').checked=Boolean(current.review);
  chosen.prompt=new Set(current.refs||[]);
  $('auto').onchange();
  showRefs();
  $('prompt').focus();
};

let voicePage=0, voiceSeq=0, voiceTimer, voiceRows=[];
function showVoice(){
 const voice=voiceRows.find(v=>v.id===$('aiVoice').value);
 const description=$('voiceDescription'), preview=$('voicePreview');
 description.textContent=voice?.description||'';
 description.hidden=!description.textContent;
 preview.pause();
 if(voice?.preview)preview.src=voice.preview;
 else{preview.removeAttribute('src');preview.load()}
 preview.hidden=!voice?.preview;
}
async function catalog(more=false){
 const seq=++voiceSeq, page=more?voicePage+1:1, select=$('aiVoice'), previous=select.value;
 const query={provider:$('vp').value,language:$('lang').value,search:$('vs').value.trim(),page};
 $('voiceStatus').textContent='Loading voices…';
 $('retryVoices').hidden=true;
 $('moreVoices').disabled=true;
 if(!more){select.disabled=true;$('voicePreview').pause()}
 try{
  const result=await req('/voices',query);
  if(seq!==voiceSeq)return;
  const merged=new Map((more?voiceRows:[]).map(v=>[v.id,v]));
  for(const voice of result.voices)merged.set(voice.id,voice);
  voiceRows=[...merged.values()];
  select.dataset.chosen=select.value;
  select.replaceChildren(new Option(voiceRows.length?'Choose a narrator':'No voices found',''));
  for(const voice of voiceRows){
   select.add(new Option(voice.accent?voice.name+' · '+voice.accent:voice.name,voice.id));
  }
  select.value=merged.has(more?select.dataset.chosen:previous)?(more?select.dataset.chosen:previous):'';
  select.disabled=!voiceRows.length;
  voicePage=page;
  $('moreVoices').hidden=!result.more;
  $('voiceStatus').textContent=voiceRows.length?voiceRows.length+' voices listed.':'No voices match this search.';
  showVoice();
 }catch(error){
  if(seq!==voiceSeq)return;
  if(!more){
   voiceRows=[];
   select.replaceChildren(new Option('Could not load voices',''));
   $('moreVoices').hidden=true;
   showVoice();
  }
  $('voiceStatus').textContent=error.message;
  $('retryVoices').hidden=false;
 }finally{
  if(seq===voiceSeq)$('moreVoices').disabled=false;
 }
}
$('aiVoice').onchange=showVoice;
$('moreVoices').onclick=()=>catalog(true);
$('retryVoices').onclick=()=>catalog();
$('vp').onchange=()=>catalog();
$('lang').onchange=()=>{if($('voice').value==='ai33')catalog()};
$('vs').oninput=()=>{
 voiceSeq++;
 clearTimeout(voiceTimer);
 $('aiVoice').disabled=true;
 $('moreVoices').disabled=true;
 voiceTimer=setTimeout(catalog,300);
};
$('vs').onkeydown=e=>{if(e.key==='Enter'){clearTimeout(voiceTimer);catalog()}};
$('voice').onchange=()=>{
 const provider=$('voice').value;
 $('audioBox').hidden=provider!=='upload';
 $('aiBox').hidden=provider!=='ai33';
 if(provider==='ai33')catalog();
 else $('voicePreview').pause();
};

let seen='';
function cards(){
  return [...$('cards').children].map(b=>({text:b.dataset.text,visual:b.querySelector('textarea').value,motion:b.querySelector('select').value,speaker:b.querySelector('input').value.trim()}));
}
function plan(){
  const text=$('script').value.trim();
  const lines=[];
  for(const para of text.split(/\n+/)){
    if(!para.trim())continue;
    const parts=typeof Intl.Segmenter==='function'?[...new Intl.Segmenter($('lang').value,{granularity:'sentence'}).segment(para)].map(v=>v.segment):[para];
    lines.push(...parts.map(v=>v.trim()).filter(Boolean));
  }
  const previous=cards(),used=new Set();
  const mapped=lines.map(line=>{
    const match=previous.find(v=>v.text===line&&!used.has(v));
    if(match)used.add(match);
    return match;
  });
  const manual=c=>c.visual!==c.text||c.motion!=='action'||c.speaker;
  const removed=previous.filter(v=>!used.has(v)&&manual(v));
  if(removed.length&&!confirm(removed.length+' edited scenes have changed. Transfer descriptions to unmatched cards in the same positions? Cards without a match will be removed.'))return false;
  seen=text;
  $('cards').replaceChildren();
  lines.forEach((line,i)=>{
    const old=mapped[i]||(!used.has(previous[i])?previous[i]:null);
    const box=el('div',undefined,'card');
    box.dataset.text=line;
    const l=el('label','Shot description'),t=el('textarea');
    t.rows=2;t.value=old&&old.visual!==old.text?old.visual:line;l.append(t);
    const motion=el('select');
    motion.setAttribute('aria-label','Scene '+(i+1)+' motion');
    for(const [v,title] of [['action','Action sequence'],['hold','Hold one pose'],['loop','One-second loop']])motion.add(new Option(title,v));
    motion.value=old?.motion||'action';
    const speaker=el('input');
    speaker.type='text';speaker.maxLength=120;speaker.value=old?.speaker||'';
    speaker.placeholder='Leave blank for silent characters';
    const speakerLabel=el('label','Speaking character (dialogue only)');
    speakerLabel.append(speaker);
    motion.onchange=()=>{speakerLabel.hidden=motion.value!=='action'};
    motion.onchange();
    box.append(el('b','Scene '+(i+1)),el('p',line),l,motion,speakerLabel);
    $('cards').append(box);
  });
  $('cardCount').textContent=lines.length?'('+lines.length+')':'';
  $('plan').textContent=lines.length?'Update cards':'Create scene cards';
  return true;
}
$('plan').onclick=()=>{if(!$('script').value.trim())return note('Enter a script first.',true);plan()};
$('script').oninput=()=>{if(seen&&seen!==$('script').value.trim())$('cardCount').textContent='· Update'};
$('produce').onclick=async()=>{
  try{
    note('');$('produce').disabled=true;
    const script=mode==='script',p=$(script?'script':'prompt').value.trim();
    if(!p)throw Error(script?'Enter a script first.':'Describe the scene first.');
    if(script&&seen!==p&&!plan())return;
    const scenes=script?cards():[{text:p,visual:p}];
    if(scenes.some(sc=>!sc.visual.trim()))throw Error('Fill in every shot description.');
    const provider=script?$('voice').value:'local';
    if(provider==='ai33'&&(!$('aiVoice').value||$('aiVoice').disabled))throw Error('Choose a narrator from the library.');
    const duration=clipTime();
    if(!script&&!(duration>=.125&&duration<=600))throw Error('Check the clip duration.');
    const data={mode,adaptive:$('adaptive').checked,autoRepair:$('autoRepair').checked,fps:fps(),lang:$('lang').value,duration,scenes,provider,
      aiVoice:$('aiVoice').value,voiceName:$('aiVoice').selectedOptions[0]?.textContent,
      style:script?$('style').value:'',refs:[...chosen[mode]],
      review:!script&&!$('reviewLine').hidden&&$('review').checked};
    if(provider==='upload'){
      const f=$('audio').files[0];
      if(!f||!f.size)throw Error('Choose an audio file.');
      if(f.size>130000000)throw Error('The audio file exceeds 130 MB.');
      data.audio=await enc(f);
    }
    const j=await req('/create',data);
    selected=j.id;
    note('');
    await refresh();
    if(innerWidth<=900)document.querySelector('.viewer').scrollIntoView({behavior:'smooth'});
  }catch(e){note(e.message,true)}finally{$('produce').disabled=false}
};
function thumb(url,alt=''){
  const im=el('img');im.src=url;im.alt=alt;im.loading='lazy';return im;
}
function openRefs(){$('refError').textContent='';$('library').showModal()}
$('refsOpen').onclick=openRefs;
function showRefs(){
  const ids=chosen[mode];
  $('chosen').replaceChildren();$('refs').replaceChildren();
  for(const r of library){
    const label=el('label',undefined,'ref'),check=el('input'),span=el('span',r.name);
    check.type='checkbox';check.checked=ids.has(r.id);
    check.onchange=()=>{if(check.checked)ids.add(r.id);else ids.delete(r.id);showRefs()};
    span.append(el('small',r.role));
    label.append(thumb('/ref/'+r.id),span,check);
    $('refs').append(label);
    if(!ids.has(r.id))continue;
    const remove=el('button');
    remove.title=r.name+' · Remove';remove.setAttribute('aria-label',remove.title);
    remove.append(thumb('/ref/'+r.id),el('span','×','remove'));
    remove.onclick=()=>{ids.delete(r.id);showRefs()};
    $('chosen').append(remove);
  }
  const add=el('button',undefined,'addRef');
  add.append(icon(ids.size?'plus':'image'));
  if(!ids.size)add.append('Choose a character or setting');
  add.setAttribute('aria-label','Choose a reference');
  add.onclick=openRefs;$('chosen').append(add);
  if(!library.length)$('refs').append(el('p','Upload your first character or setting.'));
}
$('refAdd').onclick=async()=>{
  try{
    const f=$('refFile').files[0],name=$('refName').value.trim();
    if(!f||!name)throw Error('Choose an image and enter a name.');
    if(f.size>25000000)throw Error('The reference image exceeds 25 MB.');
    $('refAdd').disabled=true;$('refError').textContent='';
    const ids=chosen[mode];
    const r=await req('/library',{role:$('role').value,name,image:await enc(f)});
    ids.add(r.id);
    await refresh();showRefs();
    $('refName').value='';$('refFile').value='';$('refAdd').closest('details').open=false;
  }catch(e){$('refError').textContent=e.message}finally{$('refAdd').disabled=false}
};

const labels={queued:'Queued',running:'Generating',paused:'Paused',error:'Stopped',done:'Ready',review:'Awaiting review',compare:'Choose a pose'};
const media=j=>'/media/'+j.id+'/';
function pose(j,i,k){
  return media(j)+'shot-'+String(i).padStart(3,'0')+'/'+String(k).padStart(6,'0')+'.jpg?v='+(j.version||j.take||0);
}
function drawJobs(){
  const root=$('jobs');root.replaceChildren();
  $('jobCount').textContent=jobs.length;
  if(!jobs.length)root.append(el('p','No projects yet.'));
  for(const j of jobs){
    const b=el('button',undefined,'job'+(selected===j.id?' active':''));
    const label=el('span',j.title);
    label.append(el('small',(j.mode==='prompt'?'Clip':'Video')+' · '+new Date(j.created*1000).toLocaleString('en-US',{dateStyle:'short',timeStyle:'short'})));
    b.append(j.version||j.latest?thumb(pose(j,0,0)):el('div',undefined,'placeholder'),label,el('small',labels[j.status]));
    b.onclick=()=>{selected=j.id;$('projects').close();render();drawJobs()};
    root.append(b);
  }
}
$('history').onclick=()=>$('projects').showModal();
let busyAction=false;
async function action(path,extra={}){
  if(busyAction||!current)return;
  busyAction=true;
  $('feedback').textContent='';
  try{
    await req('/'+path,{id:current.id,...extra});await refresh();
  }catch(e){$('feedback').textContent=e.message}finally{busyAction=false}
}
for(const id of ['pause','resume','approve','apply','discard'])$(id).onclick=()=>action(id);
$('restore').onclick=()=>action('discard');
$('changeKeys').onclick=()=>{$('directionBox').hidden=!$('directionBox').hidden;if(!$('directionBox').hidden)$('direction').focus()};
$('retake').onclick=()=>action('retake',{direction:$('direction').value});


const video=$('video');
let index=0,total=0,offsets=[],scene=0,overlay=false,stripKey='',frameRequest;
function at(n){
  let i=offsets.length-1;
  while(i>0&&offsets[i]>n)i--;
  return [i,n-offsets[i]];
}
function timecode(sec){
  return String(Math.floor(sec/60)).padStart(2,'0')+':'+(sec%60).toFixed(2).padStart(5,'0');
}
function tile(url,n,fn){
  const b=el('button',undefined,'tile');
  if(current?.status==='done'&&qualityReport?.flags.some(f=>f.index===n))b.classList.add('flagged');
  b.setAttribute('aria-label','Pose '+(n+1));
  b.append(thumb(url),el('span',String(n+1).padStart(2,'0')));
  b.onclick=fn;
  b.dataset.pos=n;
  return b;
}
function drawStrip(){
  const count=Math.min(total,Math.max(4,Math.min(12,Math.floor($('strip').clientWidth/82))));
  const start=Math.min(total-count,Math.max(0,index-Math.floor(count/2)));
  const key=[current.id,current.version,start,count].join('/');
  if(stripKey!==key){
    const root=$('strip'),cache=new Map([...root.children].map(b=>[+b.dataset.pos,b]));
    const group=[];
    for(let n=start;n<start+count;n++){
      const old=cache.get(n);
      group.push(old||tile(pose(current,...at(n)),n,()=>go(n)));
    }
    root.replaceChildren(...group);
    stripKey=key;
  }
  for(const b of $('strip').children)pressed(b,+b.dataset.pos===index);
}
function position(n){
  index=Math.max(0,Math.min(total-1,n));
  const [i,k]=at(index);
  scene=i;
  $('scene').value=i;
  $('seek').value=index;
  $('seek').style.setProperty('--pct',100*index/Math.max(total-1,1)+'%');
  $('position').textContent='Pose '+(index+1)+' / '+total;
  $('clock').textContent=timecode(index/current.fps)+' / '+timecode(total/current.fps);
  $('prev').disabled=index===0;$('next').disabled=index===total-1;
  $('ghost').hidden=!overlay||k===0||!video.paused;
  if(!$('ghost').hidden)$('ghost').src=pose(current,i,k-1);
  drawStrip();
}
function go(n){
  if(!current||$('transport').hidden)return;
  video.pause();position(n);
  video.currentTime=(index+.15)/current.fps;
  $('still').src=pose(current,...at(index));
  // Scrub the finished MP4 to see applied corrections. Onion skin compares source poses.
  $('still').hidden=!!(current.quality?.color||current.quality?.offset)&&!overlay&&!video.error;
}
function tick(){
  if(video.paused||$('transport').hidden)return;
  const n=Math.min(total-1,Math.floor(video.currentTime*current.fps+.0001));
  if(n!==index)position(n);
  frameRequest=requestAnimationFrame(tick);
}
async function togglePlay(){
  if($('transport').hidden)return;
  if(!video.paused){video.pause();return}
  if(video.ended||index===total-1)video.currentTime=0;
  try{await video.play()}catch(e){if(e.name!=='AbortError')$('feedback').textContent='Playback failed. Download the MP4 to watch it.'}
}
video.onplay=()=>{
  buttonIcon('play','pause','Pause');$('still').hidden=$('ghost').hidden=true;
  cancelAnimationFrame(frameRequest);tick();
};
video.onpause=()=>{
  buttonIcon('play','play','Play');
  cancelAnimationFrame(frameRequest);
  if(!$('transport').hidden&&overlay)position(index);
};
video.onended=()=>{if(current&&!$('transport').hidden)position(total-1)};
$('play').onclick=$('screen').onclick=togglePlay;
$('next').onclick=()=>go(index+1);
$('prev').onclick=()=>go(index-1);
$('seek').oninput=e=>go(+e.target.value);
$('scene').onchange=e=>go(offsets[+e.target.value]);
$('blend').onclick=()=>{overlay=!overlay;pressed($('blend'),overlay);go(index)};
$('repeat').onclick=()=>{video.loop=!video.loop;pressed($('repeat'),video.loop)};
$('mute').onclick=()=>{video.muted=!video.muted;buttonIcon('mute',video.muted?'mute':'sound',video.muted?'Unmute':'Mute')};
$('full').onclick=()=>{
  if(document.fullscreenElement)document.exitFullscreen();
  else if($('screen').requestFullscreen)$('screen').requestFullscreen();
  else if(video.webkitEnterFullscreen)video.webkitEnterFullscreen();
};
window.addEventListener('resize',()=>{if(!$('transport').hidden)drawStrip()});
document.addEventListener('keydown',e=>{
  if($('transport').hidden||document.querySelector('dialog[open]')||e.target.matches('input,textarea,select,button,a,summary,audio')||e.metaKey||e.ctrlKey||e.altKey)return;
  if(e.code==='Space')togglePlay();
  else if(e.key==='ArrowLeft'||e.key==='ArrowRight')go(index+(e.key==='ArrowLeft'?-1:1));
  else return;
  e.preventDefault();
});
$('edit').onclick=()=>{
  video.pause();
  $('target').src=pose(current,...at(index));
  $('repairTitle').textContent='Pose '+(index+1)+' · Fix';
  const [i,k]=at(index);
  $('repairCount').replaceChildren();
  for(let n=1;n<=Math.min(4,current.scenes[i].frames-k);n++){
    $('repairCount').add(new Option(n===1?'Only pose '+(index+1):'Pose '+(index+1)+' – '+(index+n),n));
  }
  $('correction').value='';
  $('repair').showModal();
};
$('redo').onclick=()=>{
  const [i,k]=at(index);
  $('repair').close();
  action('redo',{scene:i,frame:k,count:+$('repairCount').value,correction:$('correction').value});
};
$('wordsOpen').onclick=async()=>{
  video.pause();
  const j=current,url=media(j)+'words.json';
  $('wordsFile').href=url;
  $('wordsDialog').showModal();
  const root=$('words');
  root.textContent='Loading…';
  try{
    const words=await req(url);
    if(j.id!==current?.id)return;
    root.replaceChildren();
    for(const w of words){
      const b=el('button',w.word.trim());
      b.append(el('small',timecode(w.start)));
      b.onclick=()=>{$('wordsDialog').close();go(Math.floor(w.start*j.fps))};
      root.append(b);
    }
  }catch{root.textContent='Could not read word timings.'}
};
let qualityReport=null;
function qualitySummary(){
  const count=qualityReport?.flags.length;
  $('qualityOpen').textContent='Frame check'+(count?' · '+count:'');
  $('qualityOpen').setAttribute('aria-expanded',String(!$('findings').hidden));
}
$('qualityOpen').onclick=async()=>{
  $('findings').hidden=!$('findings').hidden;
  qualitySummary();
  if($('findings').hidden)return;
  const job=current;
  const info=$('qualityInfo'),root=$('flags');
  root.replaceChildren();
  video.pause();
  try{
    if(!qualityReport){
      info.textContent='Checking source poses…';
      $('qualityOpen').disabled=true;
      const report=await req('/inspect',{id:job.id});
      if(current!==job)return;
      qualityReport=report;
      stripKey='';$('strip').replaceChildren();drawStrip();
      qualitySummary();
    }
    const {flags,color,offset}=qualityReport;
    const stats=job.quality?'Adjusted poses · Lighting '+color+' · Framing '+offset+'. ':'Scanning leaves the file unchanged. ';
    const tracking=qualityReport.tracked?' SAM 2 tracking · '+qualityReport.tracked+' poses. ':qualityReport.visionFallback||qualityReport.engines?.includes('opencv')?' Basic checks used. ':'';
    const plan=job.autoStudio&&job.continuity?.length===0?' Additional planning unavailable. Using scene cards. ':'';
    const repair={accepted:'Alternative applied.',kept:'Original preferred.',failed:'Alternative unavailable. Original kept.',none:''};
    const extra=qualityReport.checked===undefined||!job.quality?'':' Scale '+qualityReport.zoom+' · Rejected on second pass '+qualityReport.rejected+' / '+qualityReport.checked+' · Appearance warnings '+qualityReport.identity+' / '+qualityReport.compared+'. '+(repair[qualityReport.repair]||'')+' ';
    info.textContent=stats+tracking+plan+extra+(flags.length?flags.length+' possible abrupt transitions. Fast motion may also be flagged. Select a pose to inspect it.':'No obvious jumps detected.');
    for(const f of flags){
      const b=el('button','Pose '+(f.index+1)+' · '+timecode(f.index/job.fps),'small');
      b.title='Scene '+(f.scene+1);
      if(f.boundary)b.textContent+=' · Key pose transition';
      if(f.reason&&f.reason!=='Transition')b.textContent+=' · '+f.reason;
      b.onclick=()=>{
        go(f.index);
        const target=f.target??f.index;
        const btn=$('suggest');
        btn.hidden=false;
        btn.textContent='Pose '+(target+1)+' · View suggested fix';
        btn.onclick=()=>{
          go(target);
          $('edit').click();
          $('correction').value=(f.reason==='Character'?'Match the face, clothing and proportions to the adjacent poses. ':'Match the setting, lighting and framing to the adjacent poses. ')+'Continue the movement naturally between adjacent poses.';
        };
        $('screen').scrollIntoView({block:'nearest'});
      };
      root.append(b);
    }
  }catch(e){if(current===job)info.textContent=e.message}
  finally{if(current===job)$('qualityOpen').disabled=false}
};
function showPlayer(j){
  $('suggest').hidden=true;
  qualityReport=j.quality||null;
  $('findings').hidden=true;$('qualityOpen').disabled=false;
  $('flags').replaceChildren();qualitySummary();

  $('strip').replaceChildren();stripKey='';
  $('scene').replaceChildren();offsets=[];total=0;
  j.scenes.forEach((sc,i)=>{
    offsets.push(total);
    total+=sc.frames;
    $('scene').add(new Option('Scene '+(i+1),i));
  });
  $('scene').hidden=j.scenes.length<2;
  $('seek').max=total-1;
  video.src=$('download').href=media(j)+'film.mp4?v='+j.version;
  $('download').download='stop-motion-'+j.id.slice(0,8)+'.mp4';
  $('still').src=pose(j,...at(Math.min(index,total-1)));
  $('still').hidden=false;
  $('wordsOpen').hidden=$('mute').hidden=j.mode!=='script';
  $('meta').textContent=j.fps+' poses/s · 1920 × 1080 · 24 fps'+(j.voiceName?' · '+j.voiceName:'');
  go(index);
}
function showReview(j){
  const root=$('keys');
  root.replaceChildren();
  function choose(k){
    $('still').src=pose(j,0,k);$('still').hidden=false;
    for(const b of root.children)pressed(b,+b.dataset.pos===k);
    $('badge').textContent='Key pose · '+(k+1)+' / '+j.scenes[0].frames;
  }
  for(const k of j.marks)root.append(tile(pose(j,0,k),k,()=>choose(k)));
  $('directionBox').hidden=true;$('direction').value=j.direction||'';
  choose(j.marks[0]);
}
function eta(){
  const j=current,b=$('eta');
  b.hidden=!j||j.status!=='running'||!j.estimateEnd;
  if(b.hidden)return;
  const left=Math.ceil(j.estimateEnd-Date.now()/1000);
  const when=left<=0?'Taking longer than expected. Still working…':left<60?'About 1 minute left':'About '+Math.ceil(left/60)+' min left';
  b.textContent=when+(j.draws?' · '+j.draws+' planned poses':'');
}
setInterval(eta,5000);
function render(){
  const j=jobs.find(x=>x.id===selected)||jobs[0];
  if(!j||JSON.stringify(j)===JSON.stringify(current))return;
  const changed=current?.id!==j.id;
  if(changed){index=0;overlay=false;pressed($('blend'),false);$('feedback').textContent=''}
  const done=j.status==='done', review=j.status==='review', compare=j.status==='compare';
  $('transport').hidden=true;
  video.pause();cancelAnimationFrame(frameRequest);
  current=j;selected=j.id;eta();
  estimate();
  $('title').textContent=j.title;$('title').title=j.text;
  $('kind').textContent=(j.mode==='prompt'?'CLIP':'VIDEO')+'  /  '+labels[j.status].toLocaleUpperCase('en');
  $('notice').hidden=done;
  $('notice').className=j.status==='error'?'error':'';
  $('notice').textContent=j.pauseRequested?'Pausing after the current operation.':j.note;
  $('progress').hidden=j.status!=='running'||!!j.redo;
  const count=j.scenes.reduce((n,s)=>n+s.frames,0);
  if(count){$('progress').max=count;$('progress').value=j.progress||0}else $('progress').removeAttribute('value');
  $('pause').hidden=!['running','queued'].includes(j.status)||!!j.redo;
  $('pause').disabled=!!j.pauseRequested;
  $('resume').hidden=!['error','paused'].includes(j.status);
  $('restore').hidden=!(j.status==='error'&&j.redo&&!j.replacementReady);
  $('empty').hidden=true;
  $('screen').hidden=compare;
  $('screen').classList.toggle('playable',done);
  $('cover').hidden=!!j.latest||done||review||!!j.redo;
  $('badge').hidden=done;
  $('badge').textContent=$('cover').hidden?'Last pose':'Sample scene';
  $('still').hidden=$('ghost').hidden=true;
  $('download').hidden=!j.version;
  if(j.version){
    $('download').href=media(j)+'film.mp4?v='+j.version;
    $('download').download='stop-motion-'+j.id.slice(0,8)+'.mp4';
  }
  $('transport').hidden=video.hidden=!done;
  $('reviewBox').hidden=!review;$('compareBox').hidden=!compare;
  if(done)showPlayer(j);
  else if(review)showReview(j);
  else if(compare){
    const count=j.takeCount||1,[i,k]=j.redo;
    const menu=$('comparePose');
    menu.hidden=count===1;menu.replaceChildren();
    const start=j.scenes.slice(0,i).reduce((a,t)=>a+t.frames,0)+k;
    for(let d=0;d<count;d++)menu.add(new Option('Pose '+(start+d+1),d));
    menu.onchange=()=>{
      const d=+menu.value;
      $('before').src=pose(j,i,k+d);
      $('after').src=media(j)+'candidate'+(d?'-'+d:'')+'.jpg?v='+j.candidateVersion;
    };
    $('apply').textContent=count===1?'Use new pose':'Apply all '+count+' poses';
    menu.onchange();
  }else if(j.redo||j.latest){
    $('still').src=pose(j,...(j.redo||j.latest));$('still').hidden=false;
  }
}
let pending=Promise.resolve();
function refresh(){
  pending=pending.then(async()=>{
    try{
      const data=await req('/state');
      if($('connection').className==='error')$('feedback').textContent='';
      $('connection').className='ready';$('connection').textContent='Local studio';
      if(!data)return;
      jobs=data.jobs;
      $('warning').hidden=!data.unreadable;
      $('warning').textContent=data.unreadable+' records could not be read. Check your projects folder.';
      if(JSON.stringify(library)!==JSON.stringify(data.library)){library=data.library;showRefs()}
      render();drawJobs();
    }catch(e){
      tag='';
      $('connection').className='error';$('connection').textContent='Disconnected';
      $('feedback').textContent='Could not refresh the studio. Retrying…';
      console.error(e);
    }
  });
  return pending;
}
changeMode('prompt');
refresh();
setInterval(()=>{if(!document.hidden)refresh()},2200);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
