 const logEl=$('log');
 const MAX_LOG_ROWS=600, MAX_LOG_CHARS=256*1024;
 let logChars=0, omittedRows=0, omittedEvents=0;
 const logHint=document.createElement('div');logHint.id='log-retention';logHint.className='meta';
 logEl.before(logHint);
 function retainedNotice(){
   logHint.textContent='Live display: recent '+logEl.childElementCount+' lines'+
     (omittedRows?' · '+omittedRows+' older display lines omitted':'')+
     (omittedEvents?' · '+omittedEvents+' delivery events omitted by slow view':'')+
     '. Saved diagnostic files are unchanged.';
 }
 es.addEventListener('open',()=>{logEl.replaceChildren();logChars=0;omittedRows=0;omittedEvents=0;retainedNotice();});
 es.addEventListener('diagnostics_gap',e=>{const d=JSON.parse(e.data);if(Number.isSafeInteger(d.omitted)&&d.omitted>0)omittedEvents=Math.min(Number.MAX_SAFE_INTEGER,omittedEvents+d.omitted);retainedNotice();});
 retainedNotice();
 es.addEventListener('log', e => { const line=JSON.parse(e.data);
   const atBottom = logEl.scrollHeight-logEl.scrollTop-logEl.clientHeight < 40;
   const lvl = line.includes(' ERROR ')?'lvl-ERROR':line.includes(' WARNING ')?'lvl-WARN':line.includes(' DEBUG ')?'lvl-DEBUG':'';
   const s=document.createElement('span'); s.className=lvl;
   s.textContent=line.slice(0,4096)+'\n';
   logEl.appendChild(s);logChars+=s.textContent.length;
   while(logEl.childElementCount>MAX_LOG_ROWS||logChars>MAX_LOG_CHARS){
     const first=logEl.firstElementChild;logChars-=first.textContent.length;first.remove();omittedRows=Math.min(Number.MAX_SAFE_INTEGER,omittedRows+1);
   }
   retainedNotice();
   if(atBottom) logEl.scrollTop=logEl.scrollHeight; });
