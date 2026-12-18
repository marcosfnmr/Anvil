import { bindDisclosure } from "../ui/disclosure.mjs";
const $ = selector => document.querySelector(selector);
const paths = {
  net: 'M8 3h8v6H8zM3 16h6v5H3zM15 16h6v5h-6zM12 9v4M6 16v-3h12v3',
  palette: 'M12 3a9 9 0 1 0 0 18c5 0-2-7 4-7h2c6 0 2-11-6-11ZM7 11h.5M10 7h.5M15 8h.5M7 15h.5',
  type: 'M4 8V5h16v3M12 5v14m-4 0h8',
  grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  button: 'M11 17H4V6h16v7M13 11l8 5-4 1-1 4z',
  form: 'M9 5H3v14h6m6 0h6V5h-6M10 3h4m-2 0v18m-2 0h4',
  pulse: 'M2 12h5l3-8 4 16 3-8h5',
  table: 'M3 4h18v16H3zM3 9h18M3 14h18M10 9v11',
  dialog: 'M3 4h18v14H9l-5 3v-3H3zM7 9h10m-10 4h5',
  eye: 'M2 12Q12 -3 22 12Q12 27 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 0 0 6 0',
  back: 'M20 12H4m7-7-7 7 7 7', plus: 'M12 5v14M5 12h14',
  copy: 'M9 9h11v12H9zM5 15H3V3h11v2',
  check: 'M4 12l5 5L20 6', alert: 'M12 3 2 20h20ZM12 10v4m0 3v.1',
  info: 'M21 12a9 9 0 1 0-18 0 9 9 0 0 0 18 0M12 11v5m0-9v.1'
};
function icon(name) {
  return '<svg class="av-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="' + paths[name] + '"/></svg>';
}
document.querySelectorAll('[data-icon]').forEach(node => node.outerHTML = icon(node.dataset.icon));
const styles = getComputedStyle(document.documentElement);
const token = key => styles.getPropertyValue('--anvil-' + key).trim();
let noticeTimer;
function notify(message) {
  clearTimeout(noticeTimer);
  $('#notice').textContent = message;
  noticeTimer = setTimeout(() => $('#notice').textContent = '', 3500);
}
async function copy(value) {
  try {
    await navigator.clipboard.writeText(value);
    notify('Copiado · ' + (value.startsWith('var(') ? value : value.startsWith('<svg') ? 'SVG' : 'HTML'));
  } catch {
    window.prompt('Copia el contenido seleccionado', value);
  }
}
function palette(selector, colors) {
  for (const [key,label] of Object.entries(colors)) {
    const button = document.createElement('button');
    const ref = 'var(--anvil-' + key + ')';
    button.className = 'swatch';
    button.style.setProperty('--paint',ref);
    button.title = ref;
    button.setAttribute('aria-label','Copiar ' + label + ' ' + token(key) + ' · ' + ref);
    button.innerHTML = '<span class="paint">' + icon('copy') + '</span><strong>' + label + '</strong><code>' + token(key).toUpperCase() + '</code>';
    button.onclick = () => copy(ref);
    $(selector).append(button);
  }
}
palette('#surfaces',{brand:'Cabecera',selection:'Selección',wire:'Conexión',symbol:'Equipo',line:'Borde',bg:'Fondo',panel:'Panel',raised:'Elevación',muted:'Secundario',text:'Texto'});
palette('#semantic',{accent:'Acción',success:'Correcto',info:'Información',warning:'Aviso',danger:'Error'});
for (const [key,text] of Object.entries({title:'Planta norte',heading:'Estado del proceso',body:'Supervisión de equipos',label:'Nombre del dispositivo',caption:'Última lectura hace 3 s',mono:'PLC-01 · 24,8 °C'})) {
  const row = document.createElement('div');
  row.innerHTML = '<span>' + text + '</span><code></code>';
  const sample = row.firstChild;
  if (key === 'mono') sample.className = 'av-code';
  else if (['title','heading'].includes(key)) sample.className = 'av-' + key;
  else sample.style.fontSize = 'var(--anvil-' + key + ')';
  $('#samples').append(row);
  const measure = () => row.lastChild.textContent = '--anvil-' + key + ' · ' + getComputedStyle(sample).fontSize;
  measure();
  new ResizeObserver(measure).observe(sample);
}
for (const n of [1,2,3,4,5,6,8,12,16]) {
  const key = 'space-' + n;
  $('#spacing').insertAdjacentHTML('beforeend','<div class="measure"><code>' + key + ' · ' + token(key) + '</code><span style="width:var(--anvil-' + key + ')"></span></div>');
}
for (const size of ['sm','md','lg']) {
  const key = 'radius-' + size;
  $('#radii').insertAdjacentHTML('beforeend','<div class="radius"><span style="border-radius:var(--anvil-' + key + ')"></span><code>--anvil-' + key + ' · ' + token(key) + '</code></div>');
}
for (const id of ['botones','formularios','estados','datos','dialogos','operacion','mandos']) {
  const section = document.getElementById(id);
  const example = section.querySelector('.av-card,.av-dialog').cloneNode(true);
  example.querySelectorAll('output').forEach(el => el.textContent = '');
  const code = example.outerHTML.replaceAll('><','>\n<');
  const details = document.createElement('details');
  details.innerHTML = '<summary>Ver HTML</summary><pre class="av-code"></pre><button class="av-button av-button--sm">Copiar HTML</button>';
  details.querySelector('pre').textContent = code;
  details.querySelector('button').onclick = () => copy(code);
  section.append(details);
}
const menu = $('#menu');
function toggle(open) {
  $('aside').classList.toggle('expanded',open);
  menu.setAttribute('aria-expanded',String(open));
}
menu.onclick = () => toggle(menu.getAttribute('aria-expanded') !== 'true');
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && $('aside').classList.contains('expanded')) {
    toggle(false);
    menu.focus();
  }
});
const links = [...document.querySelectorAll('nav a')];
$('#botones .av-card').onclick = event => {
  const button = event.target.closest('button');
  if (button) $('#action-result').textContent = 'Acción simulada · ' + button.textContent;
};
const form = $('#demo');
function validate(input) {
  const hint = document.getElementById(input.getAttribute('aria-describedby'));
  const valid = input.validity.valid && input.value.trim() !== '';
  input.setAttribute('aria-invalid',String(!valid));
  hint.className = valid ? 'av-caption' : 'av-error';
  hint.textContent = valid ? 'Valor válido' : input.type === 'number' ? 'Introduce un valor entre 0 y 100.' : 'Escribe un nombre.';
  return valid;
}
form.oninput = event => {
  $('#validation').textContent = '';
  if (event.target.required) validate(event.target);
};
form.onsubmit = event => {
  event.preventDefault();
  const invalid = [...form.querySelectorAll('[required]')].filter(input => !validate(input));
  $('#validation').textContent = invalid.length ? 'Revisa los campos indicados.' : 'Ejemplo válido. No se han enviado datos.';
  invalid[0]?.focus();
};
const dialog = $('dialog');
$('#open').onclick = () => { dialog.returnValue = ''; dialog.showModal(); };
dialog.onclose = () => {
  $('#open').focus();
  notify(dialog.returnValue === 'delete' ? 'Eliminación simulada' : 'Acción cancelada');
};

const devices = [
  ['scada','Estación SCADA','SCADA-01','10',170,80],
  ['hmi','Panel de operador','HMI-01','11',630,80],
  ['switch','Switch industrial','SW-01','1',400,250],
  ['plc','Controlador lógico','PLC-01','20',170,420],
  ['io','E/S remotas','IO-01','21',630,420],
  ['tank','Depósito'], ['pump','Bomba'], ['valve','Válvula'], ['sensor','Transmisor de presión'],
  ['motor','Motor'],
  ['drive','Variador de frecuencia'],
  ['heater','Calentador'],
  ['pipe','Tubería'],
  ['split','Distribuidor'],
  ['merge','Colector'],
  ['reactor','Reactor CSTR'],
  ['di','Entrada digital'],
  ['alarm','Alarma'],
  ['gateway','Pasarela'],
  ['policy','Política de consola'],
  ['station','Estación de participante'],
  ['engineering','Estación de ingeniería'],
  ['control-valve','Válvula proporcional'],

];
const equipment = key => '<svg class="av-equipment" aria-hidden="true"><use href="../ui/equipment.svg#'+key+'" width="100%" height="100%"/></svg>';
const rows = [];
for (const [key,name,id,last,x,y] of devices) {
  const tile = document.createElement('button');
  tile.dataset.kind = key;
  tile.innerHTML = equipment(key) + name;
  $('#library').append(tile);
  if (!id) continue;
  const hub = key === 'switch';
  const h = hub ? 56 : 65;
  $('#network').insertAdjacentHTML('beforeend',`
    <g class="av-node" transform="translate(${x} ${y})" tabindex="0" role="button" aria-label="${id}, ${name}" data-kind="${key}">
      <rect x="-82" y="-${h}" width="164" height="${h*2}" rx="3"/>
      <text y="${14-h}">${id}</text>
      <use href="../ui/equipment.svg#${key}" x="-57" y="-38" width="114" height="76"/>
      <text class="av-address" y="${h-8}">10.20.0.${last}</text>
    </g>`);
  if (hub) continue;
  const protocol = y < 250 ? 'Ethernet' : key === 'plc' ? 'S7 · TCP' : 'Modbus TCP';
  rows.push(y < 250 ? [id,'SW-01',protocol] : ['SW-01',id,protocol]);
  $('#protocols').insertAdjacentHTML('beforeend',`<g transform="translate(${x<400?282:518} ${y<250?174:326})"><rect x="-47" y="-11" width="94" height="22"/><text y="4">${protocol}</text></g>`);
}
const items = document.querySelectorAll('[data-kind]');
function select(key) {
  const [,name,id,last] = devices.find(item => item[0] === key);
  for (const item of items) item.setAttribute('aria-pressed',String(item.dataset.kind === key));
  $('#preview').innerHTML = equipment(key) + '<strong>'+name+'</strong>';
  const fields = [['Símbolo',key],['Formato','SVG · 96 × 64']];
  if (id) fields.push(['Etiqueta',id],['Dirección','10.20.0.'+last]);
  $('dl').innerHTML = fields.map(([k,v])=>'<dt>'+k+'</dt><dd>'+v+'</dd>').join('');
  $('#connections').innerHTML = rows.filter(row=>row.includes(id)).map(row=>'<tr><td>'+row.join('</td><td>')+'</td></tr>').join('');
  $('#export').onclick = () => copy(equipment(key).replace('../ui/', '/ui/'));
  $('#current').textContent = id || name;
}
for (const item of items) {
  item.onclick = () => select(item.dataset.kind);
  if (item.matches('.av-node')) item.onkeydown = e => {
    if (['Enter',' '].includes(e.key)) { e.preventDefault(); select(item.dataset.kind); }
  };
}
$('#addresses').onchange = e => $('#network').classList.toggle('no-ip', !e.target.checked);
let zoom = 100;
const controls = $('#zoom').children;
[...controls].forEach((button,index) => button.onclick = () => {
  zoom = index === 1 ? 100 : zoom + (index-1)*25;
  controls[0].disabled = zoom === 50;
  controls[2].disabled = zoom === 200;
  controls[1].textContent = zoom+' %';
  $('#network').style.setProperty('--network-min', 38 * zoom / 100 + 'rem');
  $('#network').style.width = $('#network').style.height = zoom+'%';
});
function route() {
  const link = links.find(a => a.hash === location.hash) || links[0];
  const network = link.hash === '#red';
  const industrial = network || link.hash === '#simbolos';
  for (const a of links) {
    $(a.hash).hidden = a !== link;
    if (a === link) a.setAttribute('aria-current','page');
    else a.removeAttribute('aria-current');
  }
  $('#route').textContent = 'Biblioteca   /   '+link.textContent;
  $('#inspector').hidden = !industrial;
  $('#current').hidden = !industrial;
  $('#zoom').hidden = $('#addresses').parentElement.hidden = !network;
  if (network && !$('.av-node[aria-pressed=true]')) select('plc');
  toggle(false);
  $('main').scrollTop = 0;
}
select('plc');
route();
addEventListener('hashchange',route);
for (const a of document.querySelectorAll('a[href^="#"]')) a.onclick = () => {
  toggle(false);
  $('main').focus({preventScroll:true});
};

const qualityChoice = $('[data-quality-choice]');
const sampleCommand = $('#operacion button.av-button--primary');
qualityChoice.onchange = () => {
  const quality = qualityChoice.value;
  const status = $('#operacion .hmi-quality');
  status.dataset.quality = quality;
  status.textContent = qualityChoice.selectedOptions[0].textContent;
  $('#operacion .hmi-console-values').dataset.stale = String(quality === 'stale');
  $('#operacion .hmi-point output').textContent = {good:'2,8 bar',stale:'2,8 bar · última lectura',waiting:'—',error:'—'}[quality];
  sampleCommand.disabled = quality !== 'good';
  $('[data-quality-note]').textContent = sampleCommand.disabled ? 'Mando bloqueado hasta recibir un dato vigente.' : 'Lectura válida para la simulación.';
};
sampleCommand.onclick = () => notify('Simulación local completada');

bindDisclosure($('#mandos .av-disclosure'));
const commands = [...document.querySelectorAll('#mandos .av-command')];
const transitions = ['En ejecución','En ejecución','En pausa','En ejecución','Detenido'];
const allowed = {'Detenido':[0], 'En ejecución':[1,2,4], 'En pausa':[3,4]};
commands.forEach((button,index) => {
  button.onclick = () => {
    const next = transitions[index];
    $('#mandos [data-run-state]').textContent = next;
    $('#sample-log').textContent = button.textContent + ' · ' + next;
    commands.forEach((command,i) => { command.disabled = !allowed[next].includes(i); });
    if (button.disabled) commands[allowed[next][0]].focus();
  };
});
