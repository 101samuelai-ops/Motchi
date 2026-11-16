window.addEventListener('message',event=>{
 if(event.source!==window||event.origin!=='https://claude.ai'||event.data?.type!=='motchi-quota-v1')return;
 const {version,status,account,organization,windows,plan,verifiedAt,quotaStatus}=event.data;
 chrome.runtime.sendMessage({version,status,account,organization,windows,plan,verifiedAt,quotaStatus}).catch(()=>{});
});
