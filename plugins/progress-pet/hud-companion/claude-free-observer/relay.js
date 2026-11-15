window.addEventListener('message',event=>{
 if(event.source!==window||event.origin!=='https://claude.ai'||event.data?.type!=='motchi-quota-v1')return;
 const {organization,windows,plan}=event.data;
 chrome.runtime.sendMessage({organization,windows,plan}).catch(()=>{});
});
