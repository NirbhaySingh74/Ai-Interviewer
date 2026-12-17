const assert=require('node:assert/strict')
const {readFileSync}=require('node:fs')
const {runInNewContext}=require('node:vm')
const elements={}
function element(){
  return {
    children:[],style:{},classList:{toggle(){}},
    append(...nodes){this.children.push(...nodes)},
    replaceChildren(){this.children=[]},
    focus(){},setAttribute(){}
  }
}
const document={
  getElementById:id=>elements[id]??=element(),
  createElement:element,createTextNode:text=>text
}
const window={addEventListener(){},matchMedia:()=>({matches:true})}
const chat=runInNewContext(readFileSync(__dirname+'/static/app.js','utf8')+
  '\n;({details,setup,current:()=>stage})',{document,window,navigator:{onLine:true}})
function send(text){
  elements.answer.value=text
  elements.reply.onsubmit({preventDefault(){}})
  return elements.history.children.at(-1).children[0].children.at(-1)
}
assert.match(send('i am nirbhay'),/Nice to meet you, Nirbhay!/)
assert.match(send('what is my name?'),/Your name is Nirbhay/)
assert.equal(chat.current(),'role')
assert.equal(chat.details.role,'')
assert.match(send('Can you help?'),/What role/)
assert.equal(chat.current(),'role')
assert.match(send('I’m applying for an AI Engineer role'),/upload/)
assert.equal(chat.details.role,'AI Engineer')
assert.equal(chat.current(),'upload')
assert.equal(elements.history.children.length,9)
for(const [message,name] of [['My name is Nirbhay Singh','Nirbhay Singh'],['Hi, I’m nora','Nora'],['Anne-Marie','Anne-Marie'],['Nirbhay','Nirbhay']]){
  chat.setup('name')
  send(message)
  assert.equal(chat.details.name,name)
}
console.log('Chat setup regression checks passed')
