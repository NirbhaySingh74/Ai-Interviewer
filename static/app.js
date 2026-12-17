const $ = id => document.getElementById(id)
const answer = $('answer')
const details = {name:'', role:''}
let stage, count, index, room, busy=false

function presence(){
  $('presence').textContent=navigator.onLine?'Priya is online':'Offline'
  $('presence').classList.toggle('offline',!navigator.onLine)
}
window.addEventListener('online',presence)
window.addEventListener('offline',presence)
presence()

const reducedMotion=window.matchMedia('(prefers-reduced-motion: reduce)')
let finishTyping

function typeReply(content,text){
  // Announce the complete message once, independently of the visual reveal.
  const spoken=document.createElement('span')
  spoken.className='spoken'
  spoken.textContent=text
  const visual=document.createElement('span')
  visual.setAttribute('aria-hidden','true')
  visual.className='typing'
  content.append(spoken,visual)

  const chat=$('conversation')
  const chars=Array.from(text)
  const duration=Math.min(2400,chars.length*21)
  const start=performance.now()+420
  let frame,shown=0

  function update(now){
    if(now>=start){
      const length=Math.min(chars.length,Math.floor((now-start)/duration*chars.length))
      if(length>shown){
        const follow=chat.scrollHeight-chat.scrollTop-chat.clientHeight<48
        visual.className='writing'
        visual.append(chars.slice(shown,length).join(''))
        shown=length
        if(follow) chat.scrollTop=chat.scrollHeight
      }
    }
    if(shown===chars.length) finishTyping()
    else frame=requestAnimationFrame(update)
  }
  finishTyping=()=>{
    cancelAnimationFrame(frame)
    const follow=chat.scrollHeight-chat.scrollTop-chat.clientHeight<48
    visual.className=''
    visual.textContent=text
    finishTyping=null
    if(follow) chat.scrollTop=chat.scrollHeight
  }
  frame=requestAnimationFrame(update)
}

function bubble(text,mine=false,animate=!mine){
  finishTyping?.()
  const row=document.createElement('div')
  row.className=mine?'message mine':'message'
  const content=document.createElement('div')
  if(!mine){
    const title=document.createElement('small')
    title.textContent='Priya · AI Interviewer'
    content.append(title)
  }
  if(animate && !reducedMotion.matches && text) typeReply(content,text)
  else content.append(document.createTextNode(text))
  row.append(content)
  $('history').append(row)
  $('conversation').scrollTop=$('conversation').scrollHeight
}

function resize(){
  answer.style.height='auto'
  answer.style.height=answer.scrollHeight+'px'
}
function show(next){
  finishTyping?.()
  stage=next
  if($('sample')) $('sample').hidden=stage!=='name'
  const setup=['name','role','upload'].indexOf(stage)
  const typing=['name','role','chat'].includes(stage)
  for(const id of ['upload','choice','call','report']) $(id).hidden=stage!==id
  $('conversation').hidden=['call','report'].includes(stage)
  $('intro').hidden=setup<0
  $('step').textContent='Interview setup · Step '+(setup+1)+' of 3'
  $('reply').hidden=!typing
  $('tools').hidden=['name','call','report'].includes(stage)
  $('back').hidden=stage==='chat'
  $('counter').textContent=stage==='chat'?'Question '+(index+1)+' of '+count:''
  $('notice').textContent=''
  if(typing){
    const label={name:'your name',role:'your target role',chat:'your answer'}[stage]
    answer.placeholder='Type '+label+' and press Enter'
    answer.setAttribute('aria-label',label)
    answer.maxLength=stage==='chat'?4000:100
    answer.value=details[stage]||''
    resize()
    if(stage!=='name'&&!busy) answer.focus()
  }
  if(stage==='report') $('report').focus()
}
const namePrompt='Hi! What’s your name?'
const rolePrompt='What role are you applying for?'
const uploadPrompt='Please upload your résumé as a PDF with selectable text. I’ll use it to prepare questions for this role. Groq processes the résumé text and your answers.'
const greeting=()=>'Nice to meet you, '+details.name.split(' ')[0]+'! '+rolePrompt

function setup(next,animate=true){
  show(next)
  $('history').replaceChildren()
  bubble(namePrompt,false,animate)
  if(next==='name') return
  bubble(details.name,true)
  bubble(greeting(),false,false)
  if(next==='role') return
  bubble(details.role,true)
  bubble(uploadPrompt,false,false)
}

// Keep setup local. Only a confirmed name and role go into the PDF request.
function setupReply(message){
  const text=message.replace(/\s+/g,' ').replace(/[.!]+$/,'').trim()
  const naming=stage==='name'
  const prompt=naming?'What name should I use?':rolePrompt
  if(/\bmy (?:full |first )?name\b/i.test(text) && /^(?:what|do|can|could|tell|remember|remind|say|repeat|please)\b/i.test(text)){
    return {reply:details.name?'Your name is '+details.name+'. '+prompt:'You haven’t told me yet. '+prompt}
  }
  const clean=text.replace(/^(?:hi|hey|hello)[,!]?\s+/i,'')
  if(/[?？]|^(?:what|when|where|why|who|how|which|can you|could you|do you|are you|is this|tell me|help|hello|hey|hi|thanks|yes|no|i don[’']t know)\b/i.test(clean)){
    return {reply:prompt}
  }
  if(naming || /^(?:my name(?: is|[’']s)|call me)\s/i.test(clean)){
    const name=clean.replace(/^(?:i am|i[’']m|im|my name(?: is|[’']s)|this is|call me|it[’']s|it is)\b[,: ]*/i,'')
    if(!/^[\p{L}][\p{L}\p{M} .’'-]*$/u.test(name) || /^(?:i|my name|my|me|applying for|a|an)$/i.test(name)){
      return {reply:'Please enter your name, for example “Nirbhay”.'}
    }
    const formatted=name.replace(/(^|[ -])(\p{Ll})/gu,(_,space,c)=>space+c.toUpperCase())
    return {name:formatted}
  }
  const role=clean.replace(/^(?:(?:i am|i[’']m|im)\s+)?(?:applying for|applying as|looking for|interested in|i want to be|my (?:target )?role is|i am|i[’']m)\b\s*/i,'')
    .replace(/^(?:the|a|an)\s+/i,'').replace(/^(?:role|position) of\s+/i,'').replace(/\s+(?:role|position)$/i,'')
  if(!/\p{L}/u.test(role) || /^(?:job|role|position|anything|none|not sure|skip|i|a|an|the)$/i.test(role)){
    return {reply:'Please share a job title, for example “AI Engineer”.'}
  }
  return {role}
}

function handleSetup(message){
  const result=setupReply(message)
  answer.value=''
  resize()
  bubble(message,true)
  if(result.reply){
    bubble(result.reply)
    return
  }
  if(result.name){
    details.name=result.name
    show('role')
    bubble(greeting())
  }else{
    details.role=result.role
    show('upload')
    bubble(uploadPrompt)
  }
}
setup('name')
if($('sample')) $('sample').onclick=()=>run('Preparing a sample interview…',async()=>{
  const plan=await post({action:'sample'})
  details.role='AI Engineer'
  details.name='Guest'
  count=plan.count
  show('choice')
  bubble('Use a sample AI Engineer résumé',true)
  bubble(plan.focus+'\n\nChoose text or video for your '+count+' questions. Groq processes your answers.')
})
$('back').onclick=()=>setup({role:'name',upload:'role',choice:'upload'}[stage],false)
$('restart').onclick=()=>{if(confirm('Start over and leave this conversation?')) restartInterview()}

async function run(message,fn){
  if(busy) return
  busy=true
  document.body.classList.add('busy')
  const controls=document.querySelectorAll('button,input,textarea')
  controls.forEach(el=>el.disabled=true)
  $('notice').textContent=message
  try{
    await fn()
    $('notice').textContent=''
  }catch(e){
    $('notice').textContent=e.message
  }finally{
    busy=false
    document.body.classList.remove('busy')
    controls.forEach(el=>el.disabled=false)
    if(!$('reply').hidden) answer.focus()
  }
}
function restartInterview(){
  if(window.interviewHost) return window.interviewHost.restart()
  location.reload()
}
async function post(data){
  const form=data instanceof FormData
  const path=form?'/api/prepare':data.action==='sample'?'/api/sample':'/api/interview'
  if(window.interviewHost){
    const result=await window.interviewHost.post(path,data)
    if(result.error) throw Error(result.error)
    return result
  }
  const r=await fetch(path,{
    method:'POST',headers:form?{}:{'Content-Type':'application/json'},
    body:form?data:JSON.stringify(data)
  })
  const result=await r.json()
  if(!r.ok) throw Error(result.error)
  return result
}

answer.oninput=resize
answer.onkeydown=e=>{
  if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){
    e.preventDefault()
    $('reply').requestSubmit()
  }
}
$('reply').onsubmit=e=>{
  e.preventDefault()
  const value=answer.value.trim()
  if(!value||busy) return
  if(stage==='name'||stage==='role'){
    handleSetup(value)
    return
  }
  run(index+1===count?'Scoring your answers…':'Saving your answer…',async()=>{
    const r=await post({action:'answer',answer:value,index})
    bubble(value,true)
    display(r)
  })
}
$('pdf').onchange=()=>{
  $('filename').textContent=$('pdf').files[0]?.name||'Choose résumé PDF'
  $('notice').textContent=''
}
$('upload').onsubmit=e=>{
  e.preventDefault()
  const file=$('pdf').files[0]
  if(!file||!file.name.toLowerCase().endsWith('.pdf')){
    $('notice').textContent='Please choose a PDF file.'
    return
  }
  const data=new FormData()
  for(const [key,value] of Object.entries(details)) data.append(key,value)
  data.append('resume',file)
  run('Reading your résumé and preparing questions…',async()=>{
    const plan=await post(data)
    count=plan.count
    show('choice')
    bubble(file.name,true)
    bubble(plan.focus+'\n\nI have '+count+' questions ready. Would you like to type your answers or speak with an avatar?')
  })
}
function display(r){
  if(r.scores){
    $('total').textContent=r.total
    $('ring').style.setProperty('--value',r.total+'%')
    $('scores').replaceChildren()
    for(const [key,value] of Object.entries(r.scores)){
      const item=document.createElement('div')
      const bar=document.createElement('progress')
      bar.max=100
      bar.value=value
      bar.setAttribute('aria-label',key)
      const number=document.createElement('span')
      number.textContent=value
      item.append(key,number,bar)
      $('scores').append(item)
    }
    for(const key of ['feedback','practice']) $(key).textContent=r[key]
    $('role').textContent=details.role
    show('report')
    return
  }
  index=r.index
  show('chat')
  $('send').setAttribute('aria-label',index+1===count?'Finish and score':'Send answer')
  bubble(r.question)
}
$('textMode').onclick=()=>run('Starting interview…',async()=>{
  const r=await post({action:'text'})
  bubble('Text interview',true)
  display(r)
})
$('videoMode').onclick=()=>run('Connecting to Beyond Presence…',async()=>{
  const r=await post({action:'video'})
  if(r.hosted){
    $('hosted').hidden=false
    $('openCall').href=r.hosted
    $('status').textContent=''
    $('audio').hidden=true
    $('finish').textContent='Get my score'
    $('switchText').hidden=false
    show('call')
    return
  }
  const {Room,RoomEvent}=await import('https://cdn.jsdelivr.net/npm/livekit-client@2/+esm')
  const mic=await navigator.mediaDevices.getUserMedia({audio:true})
  mic.getTracks().forEach(t=>t.stop())
  room=new Room()
  $('tracks').replaceChildren()
  room.on(RoomEvent.TrackSubscribed,track=>{
    const el=track.attach()
    el.autoplay=true
    $('tracks').append(el)
    $('status').textContent='Microphone on · Answer aloud after each question.'
  })
  room.on(RoomEvent.Disconnected,()=>$('status').textContent='Disconnected. Finish to retrieve your score.')
  try{
    await room.connect(r.url,r.token)
    await room.localParticipant.setMicrophoneEnabled(true)
    show('call')
  }catch(e){await room.disconnect();throw e}
})
$('switchText').onclick=()=>$('textMode').click()
$('audio').onclick=()=>room.startAudio()
$('finish').onclick=()=>run('Retrieving transcript and scoring…',async()=>{
  await room?.disconnect()
  $('audio').hidden=true
  $('finish').textContent='Retry score'
  display(await post({action:'finish'}))
})
window.addEventListener('pagehide',()=>room?.disconnect())