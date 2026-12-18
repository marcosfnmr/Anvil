const variant=new URLSearchParams(location.search).get('v');
const app=document.querySelector('#app');
const state={id:variant==='A'?'PLC-01':variant==='B'?'PT-101':'TK-101',view:0,prop:0,data:0,series:0,zoom:100,range:0,pause:false,ack:false,speed:1};
let elapsed=1122, toastTimer;
const home=!['A','B','C'].includes(variant);
function render(){
 document.body.className=home?'home':variant;
 if(home){
  app.innerHTML='<header class="top">'+logo+'<span class="divider"></span>Estudio de interfaz OT<span class="push"></span><span class="demo">Prototipos interactivos</span></header><main><p>ESTACIÓN DE BOMBEO &nbsp; / &nbsp; PLANTA NORTE</p><h1>Tres formas de trabajar en Anvil</h1><div class="cards">'+variants.map((v,i)=>'<a href="?v='+'ABC'[i]+'"><img src="'+'ABC'[i]+'.png" alt=""><article><b>0'+(i+1)+'</b><h2>'+v+'</h2><p>'+['Configura la red y consulta las propiedades de cada dispositivo.','Supervisa el proceso, revisa tendencias y reconoce avisos.','Explora la planta, compara señales y controla el tiempo simulado.'][i]+'</p><strong>Abrir propuesta '+'ABC'[i]+' '+ico('right')+'</strong></article></a>').join('')+'</div><small>Datos ficticios · Sin conexión a la planta ni a los servicios de Anvil</small></main>';
  return;
 }
 document.title='Anvil · '+variants['ABC'.indexOf(variant)];
 app.innerHTML=({A:aView,B:bView,C:cView})[variant]()+'<dialog aria-labelledby="dialog-title"><div class="sheet-head"><h2 id="dialog-title">Buscar equipo</h2>'+btn('close','close','','','Cerrar')+'</div><input type="search" aria-label="Nombre o etiqueta" placeholder="Nombre o etiqueta"><div class="results">'+tree(ids,true)+'</div></dialog><output role="status"></output>';
 document.querySelectorAll('.tabs,.doc-tabs').forEach(t=>t.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.classList.contains('active')))));
 document.querySelectorAll('g[data-id]').forEach(n=>n.classList.toggle('selected',n.dataset.id===state.id));
 tick();
}
function tick(){
 const t=document.querySelector('time'); if(t)t.textContent=new Date(Math.floor(elapsed)*1000).toISOString().slice(11,19)+(state.pause?'.'+Math.round((elapsed%1)*10):'');
}
function notify(text){
 clearTimeout(toastTimer);
 document.querySelector('output').textContent=text;
 toastTimer=setTimeout(()=>document.querySelector('output').textContent='',3200);
}
function select(id){
 state.id=id;
 if(variant==='A'&&state.view!==2)state.view=ids.indexOf(id)<5?0:1;
 if(variant==='C'&&ids.indexOf(id)<5)state.view=2;
 else if(variant==='C'&&state.view===2)state.view=0;
 if(variant==='B')state.series=id.startsWith('TK')?2:id.startsWith('P-')?1:0;
}
function action(target){
 const el=target.closest('[data-act],[data-id]');
 if(!el)return;
 const [key,value]=(el.dataset.act||'').split(':');
 const id=el.dataset.id;
 const dialog=document.querySelector('dialog');
 const openGroups=[...document.querySelectorAll('.treebody details')].map(d=>d.open);
 let message='';
 if(id){select(id);if(dialog.open)dialog.close();}
 else if(key==='search'){dialog.showModal();dialog.querySelector('input').focus();return;}
 else if(key==='close'){dialog.close();return;}
 else if(key==='validate')message='Proyecto de ejemplo · 10 equipos y 4 enlaces de red verificados.';
 else if(key==='pause')state.pause=!state.pause;
 else if(key==='step'){state.pause=true;elapsed=Math.round((elapsed+.1)*10)/10;message='Simulación en pausa · +100 ms';}
 else if(key==='ack'){state.ack=true;message='Aviso reconocido en esta demostración.';}
 else if(key==='fit')state.zoom=100;
 else if(key==='in'||key==='out')state.zoom=Math.min(175,Math.max(50,state.zoom+(key==='in'?25:-25)));
 else if(value!==undefined){state[key]=Number(value);if(key==='view')state.zoom=100;}
 const focusKey=id?'[data-id="'+id+'"]':'[data-act="'+el.dataset.act+'"]';
 const remembered=el.closest('.treebody,.rail,.doc-tabs,.properties,.readout,.c-tree,.c-inspect,.canvas,.flow');
 const selector=remembered?'.'+[...remembered.classList].at(-1)+' ':'';
 const viaKeyboard=el.matches(':focus-visible');
 render();
 document.querySelectorAll('.treebody details').forEach((d,i)=>d.open=openGroups[i]);
 if(message)notify(message);
 if(viaKeyboard){
  const next=document.querySelector(selector+focusKey)||document.querySelector(focusKey);
  if(next)next.focus({preventScroll:true});
 }
}
document.addEventListener('click',e=>{
 if(home)return;
 const menu=document.querySelector('.switch');
 if(!menu.contains(e.target))menu.open=false;
 action(e.target);
});
document.addEventListener('input',e=>{
 if(e.target.type==='search')document.querySelectorAll('.results button').forEach(b=>b.hidden=!b.textContent.toLowerCase().includes(e.target.value.toLowerCase()));
});
document.addEventListener('keydown',e=>{
 if(home)return;
 if(e.key==='Escape')document.querySelector('.switch').open=false;
 if(e.target.matches('g[data-id]')&&['Enter',' '].includes(e.key)){e.preventDefault();action(e.target);}
});
render();
if(!home)setInterval(()=>{if(!state.pause){elapsed+=[.5,1,2,5][state.speed];tick();}},1000);
