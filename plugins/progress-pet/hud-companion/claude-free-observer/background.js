chrome.runtime.onMessage.addListener((data,sender,reply)=>{
 if(!sender.tab||new URL(sender.url).origin!=='https://claude.ai')return;
 chrome.runtime.sendNativeMessage('io.motchi.claude_quota',data).then(reply).catch(()=>reply({saved:false}));return true;
});
