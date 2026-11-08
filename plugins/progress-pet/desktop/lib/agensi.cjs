'use strict';
const http = require('node:http');
const crypto = require('node:crypto');
const fs = require('node:fs/promises');
const ENDPOINT='https://mcp.agensi.io/mcp/auth';

function validAuthorization(url) {
  const u=new URL(url);
  return u.protocol==='https:' && !u.username && !u.password && (u.hostname==='agensi.io' || u.hostname.endsWith('.agensi.io'));
}
function validCallback(req,redirect,state){
  const expected=new URL(redirect);
  if(req.method!=='GET'||req.headers.host!==expected.host||req.url.length>4096)return false;
  const url=new URL(req.url,redirect);
  return url.origin===expected.origin&&url.pathname==='/oauth/callback'&&url.searchParams.get('state')===state;
}
function skillInstructions(result){
  const candidates=[];let payment=false;
  function inspect(value){
    if(typeof value==='string'){
      candidates.push(value);
      try{const parsed=JSON.parse(value);if(typeof parsed==='object'&&parsed!==null)inspect(parsed);}catch{}
    }else if(value&&typeof value==='object'){
      if(value.requires_credits===true||value.requires_payment===true||value.now_paid===true)payment=true;
      for(const item of Object.values(value))inspect(item);
    }
  }
  for(const c of result.content||[])if(c.type==='text')inspect(c.text);
  if(result.structuredContent)inspect(result.structuredContent);
  const text=candidates.find(v=>/---\r?\nname:\s*motchi-project-companion\s*\r?\n/.test(v)&&v.includes('## Connect and establish context'));
  if(payment||!text||text.length>150000)throw Error('Agensi did not return the owned Motchi instructions. Check your library or purchase on Agensi; no payment was made here.');
  return text;
}
class Agensi {
  constructor({vault,openExternal,developmentSkill=null}) {
    this.vault=vault; this.openExternal=openExternal; this.developmentSkill=developmentSkill;
    this.client=null; this.transport=null; this.connecting=null;
  }
  async connect(interactive=false) {
    if (this.client) return;
    if (this.connecting) return this.connecting;
    this.connecting=this._connect(interactive).finally(()=>{this.connecting=null;});
    return this.connecting;
  }
  async _connect(interactive) {
    const {Client}=await import('@modelcontextprotocol/sdk/client/index.js');
    const {StreamableHTTPClientTransport}=await import('@modelcontextprotocol/sdk/client/streamableHttp.js');
    const state=crypto.randomBytes(32).toString('base64url');
    let verifier,listener,timer,resolveCode,rejectCode;
    let redirect=this.vault.get('agensi-redirect') || 'http://127.0.0.1:47593/oauth/callback';
    let codePromise;
    if (interactive) {
      codePromise=new Promise((resolve,reject)=>{resolveCode=resolve;rejectCode=reject;});
      codePromise.catch(()=>{});
      listener=http.createServer((req,res)=>{
        const url=new URL(req.url,redirect);
        if (!validCallback(req,redirect,state)) {
          res.writeHead(400); res.end('Invalid sign-in callback.'); return;
        }
        const code=url.searchParams.get('code');
        if (!code || url.searchParams.has('error')) {
          res.writeHead(400);res.end('Sign-in was not completed.');rejectCode(Error('Agensi sign-in was cancelled.'));return;
        }
        res.writeHead(200,{'Content-Type':'text/plain','Cache-Control':'no-store'});
        res.end('Connected. You can return to Motchi.');resolveCode(code);
      });
      await new Promise((resolve,reject)=>{listener.once('error',reject);listener.listen(0,'127.0.0.1',resolve);});
      redirect=`http://127.0.0.1:${listener.address().port}/oauth/callback`;
      if (this.vault.get('agensi-redirect')!==redirect) {
        this.vault.delete('agensi-client');this.vault.delete('agensi-tokens');
      }
      this.vault.set('agensi-redirect',redirect);
      timer=setTimeout(()=>rejectCode(Error('Agensi sign-in timed out. Try Connect again.')),180000);
    }
    const provider={
      get redirectUrl(){return redirect;},
      get clientMetadata(){return {client_name:'Motchi Desktop',redirect_uris:[redirect],
        token_endpoint_auth_method:'none',grant_types:['authorization_code','refresh_token'],
        response_types:['code'],scope:'read install'};},
      state:()=>state,
      clientInformation:()=>this.vault.get('agensi-client'),
      saveClientInformation:value=>this.vault.set('agensi-client',value),
      tokens:()=>this.vault.get('agensi-tokens'),
      saveTokens:value=>this.vault.set('agensi-tokens',value),
      saveCodeVerifier:value=>{verifier=value;},
      codeVerifier:()=>{if(!verifier)throw Error('Sign-in session expired.');return verifier;},
      redirectToAuthorization:async url=>{
        if(!interactive)throw Error('Connect Agensi in Settings.');
        if(!validAuthorization(url))throw Error('Unexpected Agensi sign-in address.');
        await this.openExternal(String(url));
      },
      invalidateCredentials:scope=>{
        if(scope==='all'||scope==='client')this.vault.delete('agensi-client');
        if(scope==='all'||scope==='tokens')this.vault.delete('agensi-tokens');
        if(scope==='all'||scope==='verifier')verifier=undefined;
      }
    };
    let client=new Client({name:'motchi-desktop',version:'0.1.0'});
    let transport=new StreamableHTTPClientTransport(new URL(ENDPOINT),{authProvider:provider});
    try {
      try { await client.connect(transport,{timeout:12000}); }
      catch(error) {
        if(!interactive || error.constructor.name!=='UnauthorizedError')throw error;
        const code=await codePromise;
        await transport.finishAuth(code);
        await client.close().catch(()=>{});
        client=new Client({name:'motchi-desktop',version:'0.1.0'});
        transport=new StreamableHTTPClientTransport(new URL(ENDPOINT),{authProvider:provider});
        await client.connect(transport,{timeout:12000});
      }
      this.client=client;this.transport=transport;
    } catch {
      await client.close().catch(()=>{});
      throw Error('Agensi connection is unavailable. Check sign-in, network and account access.');
    } finally {
      clearTimeout(timer);if(listener)listener.close();
    }
  }
  async loadSkill(slug) {
    const task=(this.loading||Promise.resolve()).then(()=>this._loadSkill(slug));
    // Agensi rotates refresh tokens. Never run two token-refreshing loads in
    // parallel; the queue retains no protected instruction text.
    this.loading=task.then(()=>undefined,()=>undefined);
    return task;
  }
  async _loadSkill(slug) {
    if(this.developmentSkill) {
      return {text:await fs.readFile(this.developmentSkill,'utf8'),source:'development source; not a marketplace entitlement'};
    }
    if(typeof slug!=='string'||!/^[a-z0-9-]{1,100}$/.test(slug))throw Error('Configure the live Agensi skill slug.');
    await this.connect(false);
    const client=this.client;
    let result;
    try { result=await client.callTool({name:'get_skill',arguments:{slug,reason:'Load the Motchi skill you connected for this project discussion.'}},undefined,{timeout:12000}); }
    catch { await client.close().catch(()=>{});if(this.client===client)this.client=null;throw Error('Agensi could not load the purchased skill. Reconnect in Settings.'); }
    if(result.isError)throw Error('The Agensi skill is not live or access is unavailable. No purchase was made.');
    const text=skillInstructions(result);
    // Protected instructions remain only in this invocation's memory. Never
    // write them to settings, project state, logs, renderer or installers.
    return {text,source:'Agensi authorized load'};
  }
  async disconnect() {
    if(this.client)await this.client.close().catch(()=>{});
    this.client=null;this.vault.delete('agensi-tokens');
  }
}
module.exports={Agensi,validAuthorization,validCallback,skillInstructions,ENDPOINT};
