export default function(component) {
  const {parentElement, data, setTriggerValue} = component
  let frame = parentElement.querySelector('iframe')
  if (!frame) {
    frame = document.createElement('iframe')
    frame.title = 'AI Interviewer'
    frame.allow = 'microphone; autoplay'
    frame.style.cssText = 'display:block;width:100%;height:100dvh;border:0;background:white'
    parentElement.append(frame)
  }
  if (frame.dataset.page === data.pageId) {
    if (frame.pending?.id === data.reply.id) {
      frame.pending.resolve(data.reply)
      frame.pending = null
    }
    return
  }
  frame.dataset.page = data.pageId
  frame.pending = null
  frame.onload = () => {
    const doc = frame.contentDocument
    const send = payload => {
      if (frame.pending) return Promise.reject(new Error('Please wait for the current request.'))
      const id = crypto.randomUUID()
      return new Promise(resolve => {
        frame.pending = {id, resolve}
        setTriggerValue('action', {id, ...payload})
      })
    }
    doc.addEventListener('click', event => {
      const link = event.target.closest('a[href]')
      if (!link) return
      const path = link.getAttribute('href')
      if (path.startsWith('#')) {
        event.preventDefault()
        const target = doc.getElementById(path.slice(1)) || doc.body
        target.scrollIntoView()
      } else if (path.startsWith('/')) {
        event.preventDefault()
        send({path})
      }
    })
    doc.addEventListener('submit', event => {
      if (event.defaultPrevented || event.target.id) return
      event.preventDefault()
      const path = event.target.getAttribute('action') || data.page
      const values = Object.fromEntries(new FormData(event.target))
      send({path, submit:true, values})
    })
    frame.contentWindow.interviewHost = {
      restart: () => send({path:'/interview'}),
      async post(path, body) {
        if (path !== '/api/prepare') return send({path, values:body})
        const file = body.get('resume')
        if (file.size > data.limit * 1048576) throw Error('Choose a PDF up to '+data.limit+' MB.')
        const pdf = await new Promise((resolve,reject) => {
          const reader = new FileReader()
          reader.onload = () => resolve(reader.result.split(',')[1])
          reader.onerror = () => reject(Error('Could not read this PDF.'))
          reader.readAsDataURL(file)
        })
        return send({path, pdf, values:{name:body.get('name'), role:body.get('role')}})
      }
    }
  }
  frame.srcdoc = data.html
}
