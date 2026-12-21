'use strict'
const $=id=>document.getElementById(id)
const all=q=>Array.from(document.querySelectorAll(q))
const names=['Onda Cero','Cadena SER']
const fmt=n=>(n/10).toFixed(1).replace('.',',')
const clock=n=>Math.floor(n/60)+':'+String(n%60).padStart(2,'0')
const key=()=>data.channel+'-'+data.station
let data,view='remote',timer,calibration,queue=Promise.resolve(),pending=0
let lastList='',lastEvents='',lastProfiles=''
function notify(message){
 clearTimeout(timer)
 $('toast').textContent=message
 $('toast').hidden=false
 timer=setTimeout(()=>$('toast').hidden=true,3200)
}
function item(time,message){
 const row=document.createElement('div')
 row.className='item'
 const at=document.createElement('time'),text=document.createElement('span')
 at.textContent=time;text.textContent=message;row.append(at,text)
 return row
}
function outputInfo(id){
 const d=data.devices
 if(id==='tv')return ['TV · MaxPlayer',data.tvConnected?'Cliente conectado':'Esperando al reproductor']
 if(!id)return ['Salida de la Raspberry','Audio local']
 const state=d.sinks?.[id]
 return [d.names[id]||'Altavoz configurado',d.sinks===null?'Comprobando…':state==='RUNNING'?'Audio activo':state?'Conectado':'Sin salida Bluetooth']
}
function settings(){
 const d=data.devices
 const list=JSON.stringify([d,data.tvConnected])
 if(list!==lastList){
  lastList=list
  $('devices').replaceChildren()
  const ids=[...Object.keys(d.names),'tv']
  if(!ids.includes(d.selected))ids.unshift(d.selected)
  if(!ids.includes('')&&!Object.keys(d.names).length)ids.unshift('')
  for(const id of ids){
   const b=document.createElement('button'),sub=document.createElement('small')
   const [label,detail]=outputInfo(id)
   b.textContent=label;sub.textContent=detail;b.append(sub)
   b.setAttribute('aria-pressed',String(d.selected===id))
   b.onclick=()=>send('device',id)
   $('devices').append(b)
  }
 }
 $('tv').hidden=d.selected!=='tv'
 $('tvtitle').textContent=data.tvLive?'Canal de vídeo configurado':'Prueba de TV · Barras de color y radio'
 $('tvurl').textContent=location.origin+'/radio.m3u'
 $('remove').disabled=!(key() in data.profiles)
 const profiles=JSON.stringify([data.profiles,key()])
 if(lastProfiles!==profiles){
  lastProfiles=profiles
  $('profiles').replaceChildren()
  for(const [k,v] of Object.entries(data.profiles).sort()){
   const [channel,station]=k.split('-')
   const label=data.channels[channel]+' · '+names[station]+(key()===k?' · Actual':'')
   $('profiles').append(item(fmt(v)+' s',label))
  }
  if(!Object.keys(data.profiles).length)$('profiles').textContent='Todavía no hay perfiles guardados.'
 }
}
function draw(){
 const d=data
 $('mode').dataset.mode=d.mode
 $('mode').textContent=d.mode==='idle'?'En reposo':d.mode==='paused'?'Pausa · '+clock(d.remaining):'En partido'
 if(!$('channel').options.length)d.channels.forEach((v,i)=>$('channel').add(new Option(v,i)))
 $('channel').value=d.channel
 all('[data-station]').forEach((b,i)=>{
  b.setAttribute('aria-pressed',String(d.station===i))
  b.querySelector('meter').value=d.available[i]
  b.querySelector('span').textContent=fmt(d.available[i])+' / 300 s'
 })
 $('auto').textContent=d.automatic?(key() in d.profiles?'Perfil guardado':'Automático'):'Manual'
 if(!$('delay').matches(':active')){
  $('number').textContent=fmt(d.delay)
  $('delay').value=d.delay
 }
 $('wait').textContent=d.mode!=='idle'&&d.delay>d.available[d.station]?'Faltan '+fmt(d.delay-d.available[d.station])+' s':''
 if(!$('volume').matches(':active')){
  $('volume').value=d.volume
  $('vol').textContent=d.volume+'%'
 }
 const [name,detail]=outputInfo(d.devices.selected)
 $('speaker').textContent=name
 $('status').textContent=detail+' · '+(d.devices.selected==='tv'&&!d.tvConnected&&d.playing?'Abre la lista M3U':d.status)
 $('play').textContent=d.mode==='idle'?'▶  Empezar partido':d.playing?'Ⅱ  Pausar':'▶  Reanudar'
 $('end').hidden=d.mode==='idle'
 if(view==='settings')settings()
}
async function request(url,body){
 const ctrl=new AbortController(),timeout=setTimeout(()=>ctrl.abort(),5000)
 try{
  const res=await fetch(url,{cache:'no-store',signal:ctrl.signal,...(body?{
   method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)
  }:{})})
  if(!res.ok)throw Error('HTTP '+res.status)
  return await res.json()
 }finally{clearTimeout(timeout)}
}
function send(action,value){
 pending++
 queue=queue.then(async()=>{
  let body
  if(action==='step'){
   value=Math.min(3000,Math.max(0,data.delay+value));action='delay'
  }
  if(action)body=action==='finish'?{action}:{action,value}
  data=await request('/state',body)
  $('error').hidden=true
  $('controls').disabled=false
  draw()
  if(action==='save')notify('Perfil guardado en la Raspberry')
  if(action==='import'){
   notify('Perfiles importados sin sobrescribir los existentes')
   $('import').hidden=true
  }
  if(action==='delete')notify('Perfil eliminado')
  if(action==='refresh')notify('Buscando altavoces vinculados…')
  if(view==='history'){
   const events=await request('/activity')
   const signature=JSON.stringify(events)
   if(lastEvents!==signature){
    lastEvents=signature
    $('events').replaceChildren(...events.map(([t,l,m])=>item(t,(l==='INFO'?'':l+' · ')+m)))
   }
  }
 }).catch(e=>{
  $('error').hidden=false
  $('controls').disabled=true
  if(action)notify('No se pudo confirmar el cambio · '+e.message)
 }).finally(()=>pending--)
}
function show(next){
 view=next
 for(const b of all('[data-view]')){
  $(b.dataset.view).hidden=b.dataset.view!==view
  b.setAttribute('aria-pressed',String(b.dataset.view===view))
 }
 window.scrollTo(0,0)
 if(data)draw()
 send(next==='settings'?'refresh':null,0)
}
for(const b of all('[data-view]'))b.onclick=()=>show(b.dataset.view)
for(const b of all('[data-step]'))b.onclick=()=>send('step',Number(b.dataset.step))
for(const b of all('[data-station]'))b.onclick=()=>send('station',Number(b.dataset.station))
$('channel').onchange=e=>send('channel',+e.target.value)
$('auto').onclick=()=>send('automatic',Number(!data.automatic))
$('play').onclick=()=>send('play',Number(!data.playing))
$('end').onclick=()=>{if(confirm('¿Terminar el partido y vaciar ambos búferes?'))send('finish')}
$('output').onclick=()=>show('settings')
$('refresh').onclick=()=>send('refresh',0)
$('save').onclick=()=>send('save',0)
$('remove').onclick=()=>{if(confirm('¿Borrar el perfil actual de la Raspberry?'))send('delete',0)}
$('live').onclick=()=>send('delay',0)
$('volume').oninput=e=>$('vol').textContent=e.target.value+'%'
$('delay').oninput=e=>$('number').textContent=fmt(+e.target.value)
for(const id of ['volume','delay'])$(id).onchange=e=>send(id,+e.target.value)
$('sync').onclick=()=>{
 if(!data.playing)return notify('Empieza o reanuda el partido para calibrar')
 calibration={key:key(),delay:data.delay}
 $('title').textContent='1 / 2 · Escucha la radio'
 $('hint').textContent='Pulsa al oír una jugada clara. El tiempo se sumará al retardo actual.'
 $('mark').textContent='Lo he oído'
 $('cal').showModal()
}
$('cancel').onclick=()=>$('cal').close()
$('mark').onclick=()=>{
 if(!data.playing||key()!==calibration.key||data.delay!==calibration.delay){
  $('cal').close();return notify('Ha cambiado la reproducción. Vuelve a calibrar.')
 }
 if(calibration.start===undefined){
  calibration.start=performance.now()
  $('title').textContent='2 / 2 · Mira la TV'
  $('hint').textContent='Pulsa al ver la misma jugada en pantalla.'
  $('mark').textContent='Lo he visto'
 }else{
  const delay=data.delay+Math.round((performance.now()-calibration.start)/100)
  $('cal').close()
  send('delay',Math.min(3000,delay))
  if(delay>3000)notify('Se ha alcanzado el límite de 300 segundos')
 }
}
send()
setInterval(()=>{if(!pending&&!document.hidden)send()},2000)
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!pending)send()})
if(window.isSecureContext&&'serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{})

try{
 const old=JSON.parse(localStorage.getItem('rs-v1-false')||'{}')
 if(Object.keys(old).length){
  $('import').hidden=false
  $('import').onclick=()=>send('import',old)
 }
}catch{}
