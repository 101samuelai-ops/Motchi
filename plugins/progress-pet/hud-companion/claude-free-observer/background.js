chrome.runtime.onMessage.addListener((data,sender,reply)=>{
 if(!sender.tab)return;
 let url;try{url=new URL(sender.url);}catch{return;}
 if(data?.version===3){
  if(url.origin!=='https://claude.com'||url.pathname!=='/app-unavailable-in-region'||data.status!=='region-blocked')return;
 }else if(url.origin!=='https://claude.ai')return;
 chrome.runtime.sendNativeMessage('io.motchi.claude_quota',data).then(reply).catch(()=>reply({saved:false}));return true;
});
