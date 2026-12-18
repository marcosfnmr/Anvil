const paths={
 tree:'M3 3h7v6H3zM6 9v10h7M6 13h7M13 10h8v5h-8zM13 17h8v5h-8z',
 folder:'M2 5h8l2 3h10v12H2zM2 10h20',box:'M12 2 2 7v10l10 5 10-5V7zM2 7l10 5 10-5M12 12v10',
 net:'M8 3h8v6H8zM3 16h6v5H3zM15 16h6v5h-6zM12 9v4M6 16v-3h12v3',
 cpu:'M5 5h14v14H5zM9 9h6v6H9zM8 2v3m4-3v3m4-3v3M8 19v3m4-3v3m4-3v3M2 8h3m-3 4h3m-3 4h3m14-8h3m-3 4h3m-3 4h3',
 screen:'M2 4h20v13H2zM12 17v4m-5 0h10M6 12l3-3 3 2 5-4',grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 plant:'M3 21V10l6 4V9l6 4 1-10h4l1 18zM7 17h1m4 0h1m4 0h1',
 trend:'M3 3v18h18M6 15l4-5 4 3 7-8',pulse:'M2 12h5l3-9 4 18 3-9h5',bell:'M4 17h16l-2-4V9a6 6 0 0 0-12 0v4zM10 21h4',
 alert:'M12 3 2 21h20ZM12 10v4m0 3v.1',play:'M6 4v16l13-8z',pause:'M7 5h3v14H7zM14 5h3v14h-3z',next:'M5 5v14l11-7zM19 5v14',down:'m6 9 6 6 6-6',right:'m9 6 6 6-6 6',back:'M21 12H3m7-7-7 7 7 7',plus:'M4 12h16M12 4v16',minus:'M4 12h16',fit:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',search:'M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0Zm-2 6 6 6',check:'m4 12 5 5L20 6',clock:'M21 12a9 9 0 1 0-18 0 9 9 0 0 0 18 0ZM12 7v5l4 2',
 device:'M4 3h16v18H4zM4 10h16M8 6h2m-2 8h2m-2 3h2',list:'M8 5h13M8 12h13M8 19h13M3 5h1m-1 7h1m-1 7h1',
 layers:'M2 8l10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5',
 tank:'M5 6q7-6 14 0v12q-7 6-14 0zM5 6q7 6 14 0M5 15q7 5 14 0',pump:'M20 12a8 8 0 1 1-16 0 8 8 0 0 1 16 0ZM7 18l-3 3h16l-3-3M8 6l10 6-10 6',
 close:'M5 5l14 14M5 19 19 5',settings:'M3 6h8m4 0h6M3 12h3m4 0h11M3 18h11m4 0h3M11 4h4v4h-4zM6 10h4v4H6zM14 16h4v4h-4z',
 drop:'M12 2C10 6 5 10 5 15a7 7 0 0 0 14 0C19 10 14 6 12 2ZM8 15q0 3 3 3',
 book:'M4 3h16v18H4zM8 3v18m4-13h4m-4 4h4',
 pointer:'M4 3l16 9-7 1-3 7z',user:'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21a8 7 0 1 1 16 0',
 pin:'M5 3h14l-3 4v5l3 3H5l3-3V7zM12 15v7',eye:'M2 12Q12 -3 22 12Q12 27 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 0 0 6 0',
};
const ico=(name,size=17)=>'<svg aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[name]+'"/></svg>';
const logo='<span class="logo"><svg viewBox="0 0 36 32" width="32" height="30" fill="currentColor" aria-hidden="true"><path d="M1 4h34v6h-5l-8 8H12L4 11h10l4 3 4-4H7zM12 20h10l6 8H6z"/></svg>ANVIL</span>';
const many=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('');
const txt=(x,y,s,size=13,color='currentColor',w=500,anchor='middle')=>'<text x="'+x+'" y="'+y+'" font-size="'+size+'" fill="'+color+'" font-weight="'+w+'" text-anchor="'+anchor+'">'+s+'</text>';
const group=(x,y,content)=>'<g transform="translate('+x+' '+y+')">'+content+'</g>';
const rect=(x,y,w,h,fill,r=0)=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+fill+'"/>';
const path=(d,c,w=2,fill='none',extra='')=>'<path d="'+d+'" stroke="'+c+'" stroke-width="'+w+'" fill="'+fill+'" '+extra+'/>';
const hit=(id,content)=>'<g role="button" class="hit" tabindex="0" data-id="'+id+'" aria-label="Inspeccionar '+id+'">'+content+'</g>';
const svg=(w,h,body,cls='')=>'<svg class="'+cls+'" viewBox="0 0 '+w+' '+h+'" xmlns="http://www.w3.org/2000/svg">'+body+'</svg>';
function trend(w,h,series=0,area=true,n=96){
 const colors=['#008675','#3578db','#d68b21','#a0e655','#5dc9ff','#ae91ff'];
 const coords=Array.from({length:n},(_,i)=>{const a=i/(n-1),t=a*11+series*1.41;return [a*w,h*(.50+.15*Math.sin(t*.72)+.095*Math.cos(t*2.7)+.035*Math.sin(t*7.7)+.02*Math.sin(t*23)-.17*a+.23*Math.exp(-((a-.68)**2)*1300))]});
 const endpoint=[.6,.29,.258,.258,.414,.48][series];
 for(let j=0;j<5;j++){const point=coords[n-5+j]; point[1]+=(h*endpoint-point[1])*j/4}
 const d='M'+coords.map(v=>v.map(x=>x.toFixed(1)).join(',')).join(' ');
 return (area?path(d+'V'+h+'H0Z','none',0,colors[series],'opacity=".09"'):'')+path(d,colors[series],2,'none','vector-effect="non-scaling-stroke"');
}
function hardware(kind){
 return '<use href="./equipment.svg#'+kind+'" x="-60" y="-40" width="120" height="80" color="#183e59"/>';
}
function network(){
 let wire='';const line=(d,label,x,y)=>{wire+=path(d,'#12967f',3)+rect(x-43,y-11,86,20,'#f8fbfc',3)+txt(x,y+3,label,11,'#167362',600)};
 line('M175 130V175H400V218','Ethernet',248,175);
 line('M625 130V175H400','Ethernet',552,175);
 line('M400 262V322H175V375','S7 · TCP',249,322);
 line('M400 322H625V375','Modbus TCP',552,322);
 const device=(id,k,x,y,title,ip)=>group(x,y,hit(id,(state.id===id?'<rect x="-107" y="-75" width="214" height="158" fill="#e2f2ff" stroke="#1973bb" stroke-width="1.8" rx="5"/>'+[-107,107].map(a=>[-75,83].map(b=>rect(a-3,b-3,6,6,'#1579bc')).join('')).join(''):'')+rect(-92,-59,184,121,'transparent')+hardware(k)+rect(-45,k==='switch'?-47:-66,90,17,state.id===id?'#e2f2ff':'#f8fbfc',2)+rect(-43,k==='switch'?29:53,86,17,state.id===id?'#e2f2ff':'#f8fbfc',2)+txt(0,k==='switch'?-34:-53,title,14,'#1a394f',700)+txt(0,k==='switch'?42:66,ip,13,'#425f70')+rect(-6,k==='switch'?-25:-45,12,6,'#159377',1)));
 return svg(800,520,wire+device('SCADA-01','scada',175,85,'SCADA-01','10.20.0.10')+device('HMI-01','hmi',625,85,'HMI-01','10.20.0.11')+device('SW-01','switch',400,240,'SW-01','10.20.0.1')+device('PLC-01','plc',175,419,'PLC-01','10.20.0.20')+device('IO-01','io',625,419,'IO-01','10.20.0.21'),'graphic');
}
function processView(){
 const teal='#008d80',ink='#213f4b',muted='#597582';
 const tank=(id,x,level,name)=>group(x,100,hit(id,
 '<rect x="-78" y="0" width="156" height="174" rx="14" fill="#eff5f7" stroke="'+(state.id===id?teal:'#78949f')+'" stroke-width="2.5"/>'+
 rect(-72,168-level*1.6,144,level*1.6,'url(#water)',7)+path('M-71 '+(168-level*1.6)+'h142',teal,2)+
 many(9,i=>path('M-70 '+(18+17*i)+'h'+(i%2?7:13),'#668a91',1.2))+
 txt(0,-32,id,14,ink,700)+txt(0,-13,name,13,muted)+txt(0,95,level.toFixed(1).replace('.',',')+' %',26,ink,700)+txt(0,117,Math.round(level*10)+' L',13,ink)+rect(-61,175,16,10,'#7c96a0')+rect(45,175,16,10,'#7c96a0')));
 const pipe=(d,on=true)=>path(d,'#d7e3e7',11,'none','stroke-linejoin="round"')+path(d,on?teal:'#90a4ae',4,'none','stroke-linejoin="round"');
 const valve=(x,y)=>group(x,y,path('M-14-10 14 10V-10L-14 10Z',teal,2,'#d6f4ea')+path('M0 0v-18m-8 0h16',teal,2.5));
 const pump=(id,x,y,on)=>group(x,y,hit(id,'<circle r="28" fill="'+(on?'#def6ed':'#eef3f6')+'" stroke="'+(on?teal:'#8398a4')+'" stroke-width="3"/>'+path('M-13-15 17 0-13 15Z',on?teal:'#829aa7',2,on?teal:'#829aa7')+txt(0,51,id,14,ink,700)+txt(0,70,on?'En marcha':'Reserva',12,on?'#04766b':muted)));
 return svg(840,375,'<defs><linearGradient id="water" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#ace8e3"/><stop offset="1" stop-color="#70cdc9"/></linearGradient></defs>'+
 pipe('M10 190H142M220 218H295V146H532V218H630M755 190H830')+pipe('M295 218V283H532V218',false)+
 tank('TK-101',141,74.2,'Agua bruta')+tank('TK-102',697,58.6,'Agua tratada')+
 pump('P-101',399,146,true)+pump('P-102',399,283,false)+valve(491,146)+valve(576,218)+
 path('M337 146v-57h62','#658391',1.5,'none','stroke-dasharray="4 3"')+
 hit('PT-101',rect(320,25,156,62,'#eef5f6',9)+txt(398,47,'PT-101  ·  Presión',13,muted,600)+txt(398,72,'2,80 bar',21,ink,700))+
 txt(263,246,'42,6 m³/h',13,ink,600)+txt(491,115,'V-101',12,muted,600)+txt(576,189,'V-102',12,muted,600)+
 [[33,190],[263,218],[452,146],[795,190]].map(([x,y])=>group(x,y,path('M-5-7 6 0-5 7Z',teal,1,teal))).join(''),'graphic');
}
const ellipse=(x,y,rx,ry,c,stroke='none')=>'<ellipse cx="'+x+'" cy="'+y+'" rx="'+rx+'" ry="'+ry+'" fill="'+c+'" stroke="'+stroke+'"/>';
function iso(){
 const steel='#7890a0',lime='#b5e76d',aqua='#54d8e6';
 const defs='<defs><linearGradient id="steel"><stop stop-color="#273542"/><stop offset=".2" stop-color="#556b7e"/><stop offset=".48" stop-color="#364a5c"/><stop offset=".8" stop-color="#1b2a39"/><stop offset="1" stop-color="#435565"/></linearGradient><linearGradient id="aqua"><stop stop-color="#1f5264"/><stop offset=".25" stop-color="#2e8a98"/><stop offset=".85" stop-color="#154958"/><stop offset="1" stop-color="#317282"/></linearGradient></defs>';
 function tank(id,x,y,h,level){
 const r=83,ly=-h*level/100;
 return group(x,y,hit(id,ellipse(3,10,99,44,'#0b121a')+ellipse(0,5,90,42,'#334557','#6a8197')+ellipse(0,0,r,38,'#1b2a39')+
 rect(-r,-h,2*r,h,'url(#steel)')+ellipse(0,-h,r,38,'#34485b','#94a7ba')+
 rect(-r,ly,2*r,-ly,'url(#aqua)')+ellipse(0,0,r,38,'url(#aqua)')+ellipse(0,ly,r,38,'#3b949f','#60dae5')+
 path('M-83 0a83 38 0 0 0 166 0M-83 -7a83 38 0 0 0 166 0','#9cb2be',1.5)+
 path('M-83 '+(-h)+'a83 38 0 0 0 166 0M-83 '+(-h+5)+'a83 38 0 0 0 166 0','#9bb1bd',1.5)+
 many(12,i=>{const a=i*Math.PI/6,dx=Math.sin(a)*78,dy=Math.cos(a)*35-h;return path('M'+dx+' '+dy+'v-16','#b0c1ca',1.4)})+
 ellipse(0,-h-16,78,35,'none','#b0c1ca')+ellipse(0,-h-8,78,35,'none','#748c9a')+
 ellipse(0,-h-5,25,12,'#617588','#9baab4')+ellipse(0,-h-9,24,11,'#3b5364','#90a5b2')+
 path('M-60 25v-'+(h+15)+'m18 7v'+(h+15),'#a7bac9',2)+many(Math.floor(h/10)+1,i=>path('M-60 '+(19-i*10)+'l18 6','#acbfca',1.4))+
 rect(-19,ly+8,78,25,'#112531',3)+txt(20,ly+26,level.toFixed(1).replace('.',',')+' %',15,'#c7ffff',700)+
 txt(0,-h-74,id,15,'#e7f2fe',700)+path('M0 '+(-h-65)+'v24','#9baebc',1,'none','stroke-dasharray="3 3"')));
 }
 function tube(d,on=true){return path(d,'#101a23',17,'none','stroke-linejoin="round"')+path(d,on?'#307b80':'#495967',12,'none','stroke-linejoin="round"')+path(d,on?'#6cdee1':'#8796a2',4,'none','stroke-linejoin="round" transform="translate(0,-2)"')+path(d,on?'#c5faf5':'#adb8c3',1.5,'none','stroke-dasharray="8 16"');}
 function motor(id,x,y,on){
 const c=on?lime:'#96aabd';
 return group(x,y,hit(id,path('M-56 4 2-23 60 4 2 31Z','#677a89',1,'#344556')+path('M-56 4v9L2 40l58-27V4L2 31Z','#324659',1,'#172534')+path('M-30-10 8-29 33-5-7 16Z',steel,1,'#5e7686')+
 many(7,i=>group(i*5-24,2-i*2.35,ellipse(0,0,14,18,'#2c4151','#8aa0b1')))+ellipse(-25,3,14,18,'#465d6e',c)+ellipse(-25,3,8,11,c)+ellipse(22,-12,18,23,'#41596a','#92a9ba')+ellipse(26,-13,15,20,'#253b4c',c)+rect(-12,-27,20,10,c,2)+txt(0,60,id,14,c,700)));
 }
 return svg(860,490,defs+
 path('M30 240 425 54 832 244 437 435Z','#435769',1.4,'#1b2b38')+path('M30 240v14l407 191 395-187v-14L437 435Z','#3c5264',1,'#14202b')+
 many(15,i=>path('M'+(30+i*27.13)+' '+(240+i*13)+'l395-186M'+(30+i*26.33)+' '+(240-i*12.4)+'l407 195','#2b4151',1))+
 tube('M53 236 163 186 203 206')+tank('TK-101',206,223,126,74.2)+tank('TK-102',649,218,122,58.6)+
 tube('M243 246 343 293 449 244 500 268 598 222')+tube('M343 293 343 325 428 365 538 312 538 250',false)+
 tube('M714 241 767 266 805 248')+motor('P-101',415,255,true)+motor('P-102',441,354,false)+
 hit('PT-101',path('M512 261v-96l-28-16','#879dac',1.5)+ellipse(512,261,5,5,lime)+rect(370,93,135,56,'#12212c',6)+txt(437,114,'PT-101',12,'#a5bacd',600)+txt(437,136,'2,80 bar',18,'#f1f7fc',700))+
 path('M304 276v-18l-17-8v23ZM304 276v-18l17 8v22Z','#a0eef0',1,'#227580')+path('M304 264v-22','#9fd9e0',4)+ellipse(304,242,14,6,'#18394a',aqua)+txt(315,219,'V-101',12,'#b7d3de',600)+
 path('M553 250v-18l-17 8v20ZM553 250v-18l17-8v20Z','#a0eef0',1,'#227580')+path('M553 240v-24','#9fd9e0',4)+ellipse(553,216,14,6,'#18394a',aqua)+txt(543,198,'V-102',12,'#b7d3de',600),'graphic');
}
