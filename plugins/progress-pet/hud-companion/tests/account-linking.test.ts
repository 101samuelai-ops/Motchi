import { observedUsage, claudeFreePolicy } from "../upstream-overlay/agent-connection-state.ts";
import { test } from "node:test";
import assert from "node:assert/strict";
import { accountView, configurationAccess, allowanceText } from "../upstream-overlay/agent-connection-state.ts";
import type { Snapshot, Provider } from "@agent-hud/protocol";

const now=Date.parse("2026-11-14T10:00:00Z");
const stamp=new Date(now-30_000).toISOString();
function fixture(){
 const source={id:"copilot",enabled:true,detected:true,name:"Copilot",accountStatus:{status:"ready"}} as Provider;
 const snapshot={accounts:[{id:"a",provider:"copilot",label:"Free account",plan:"free",current:true,stale:false,checkedAt:stamp}],
 quotas:[{id:"q",vendor:"copilot",accountId:"a",usedPercent:100,status:"critical",observedAt:stamp,resetAt:new Date(now+300_000).toISOString()}],
 sessions:[],billing:[],approvals:[],connection:{clientHooks:{clients:[]}},sourcePreferences:{}} as unknown as Snapshot;
 return {source,snapshot};
}
test("a free exhausted account is linked and retains zero remaining, not unavailable",()=>{
 const {snapshot,source}=fixture(),v=accountView(snapshot,source,now);
 assert.equal(v.linked,true);assert.equal(v.quotaLabel,"Limits available");assert.equal(v.windows[0].usedPercent,100);
});
test("sign-out overrides cached account and quota success",()=>{
 const {snapshot,source}=fixture();source.accountStatus!.failure="signedOut";
 const v=accountView(snapshot,source,now);assert.equal(v.linked,false);assert.equal(v.canManageAccount,false);assert.equal(v.accountLabel,"Sign in again");assert.equal(v.quotaFresh(v.windows[0]),false);
});
test("old data and passed reset never become fresh just by reopening settings",()=>{
 const {snapshot,source}=fixture();let v=accountView(snapshot,source,now+16*60_000);
 assert.equal(v.linked,false);assert.equal(v.quotaLabel,"Last reported limits");assert.equal(v.canManageAccount,true);
 snapshot.quotas[0].resetAt=new Date(now-1).toISOString();v=accountView(snapshot,source,now);assert.equal(v.quotaFresh(v.windows[0]),false);
});
test("retired account quotas cannot be attached to the new current account",()=>{
 const {snapshot,source}=fixture();snapshot.accounts![0].current=false;
 snapshot.accounts!.push({...snapshot.accounts![0],id:"b",current:true});
 const v=accountView(snapshot,source,now);assert.equal(v.accounts[0].id,"b");assert.equal(v.windows.length,0);assert.equal(v.quotaLabel,"Limits unavailable");
});
test("unknown allowance and invalid percentage do not imply zero or unlimited",()=>{
 const {snapshot,source}=fixture();snapshot.quotas[0].usedPercent=null;
 assert.equal(accountView(snapshot,source,now).quotaLabel,"Last reported limits");
 snapshot.quotas[0].usedPercent=NaN;assert.equal(accountView(snapshot,source,now).quotaLabel,"Last reported limits");
 snapshot.quotas=[];assert.equal(accountView(snapshot,source,now).quotaLabel,"Limits unavailable");
});
test("provider chats are not guessed to belong to a visible account",()=>{
 const {snapshot,source}=fixture();snapshot.sessions=[{id:"other",source:"claude"},{id:"own",source:"copilot"}] as Snapshot["sessions"];
 const v=accountView(snapshot,source,now);assert.deepEqual(v.sessions.map(s=>s.id),["own"]);assert.equal("accountId" in v.sessions[0],false);
});
test("account visibility never enables live status or approval hooks",()=>{
 const {snapshot,source}=fixture();snapshot.sourcePreferences={copilot:{live:false}};const before=JSON.stringify(snapshot);
 const v=accountView(snapshot,source,now);assert.equal(v.live,false);assert.equal(JSON.stringify(snapshot),before);
});
test("quota-only shared readers are visible without inventing a chat",()=>{
 const {snapshot,source}=fixture();source.id="qoder-work";source.accountStatus!.webSignIn={provider:"qoder",sites:[]};
 snapshot.accounts![0].provider="qoder";snapshot.quotas[0].vendor="qoder";
 const v=accountView(snapshot,source,now);assert.equal(v.accounts.length,1);assert.equal(v.sessions.length,0);
});

test("setup cannot bypass sign-out with old credentials or quotas",()=>{
 const {snapshot,source}=fixture();source.accountStatus!.failure="signedOut";source.accountStatus!.configured=true;
 assert.equal(configurationAccess(snapshot,source,now).ready,false);
});
test("saved API or local-client configuration can be set up without a subscription quota",()=>{
 const {snapshot,source}=fixture();snapshot.accounts=[];snapshot.quotas=[];
 assert.equal(configurationAccess(snapshot,source,now).ready,false);
 source.accountStatus!.configured=true;assert.equal(configurationAccess(snapshot,source,now).ready,true);
 source.accountStatus!.configured=false;source.discovery={installed:true,configured:true,usage:false,evidence:[]};
 assert.equal(configurationAccess(snapshot,source,now).ready,true);
});
test("temporary quota outages retain setup access but never claim fresh limits",()=>{
 const {snapshot,source}=fixture();source.accountStatus!.status="error";source.accountStatus!.failure="transient";
 assert.equal(configurationAccess(snapshot,source,now).ready,true);
 assert.equal(accountView(snapshot,source,now).linked,false);
});

test("a signed-in account with no published quota stays linked with unknown limits",()=>{
 const {snapshot,source}=fixture();source.id="claude";snapshot.accounts![0].provider="claude";snapshot.quotas=[];
 const view=accountView(snapshot,source,now);
 assert.equal(view.linked,true);assert.equal(view.quotaLabel,"Limits unavailable");
});
test("native quota quantities retain credits and exhausted zero without guessing tokens",()=>{
 const {snapshot}=fixture(),q=snapshot.quotas[0];
 assert.equal(allowanceText({...q,nativeUsage:{capacity:200,used:0,unit:"credits"}} as typeof q),"200 of 200 credits remaining");
 assert.equal(allowanceText({...q,nativeUsage:{capacity:200,used:200,unit:"credits"}} as typeof q),"0 of 200 credits remaining");
 assert.equal(allowanceText({...q,usedPercent:null,nativeUsage:{capacity:0,used:0,unit:"credits"}} as typeof q),"Remaining unavailable");
});

 test("observed usage updates without double-counting children or inventing Free capacity",()=>{
 const {snapshot}=fixture();
 snapshot.sessions=[{id:"root",source:"claude",tokens:120,parentId:null,updatedAt:new Date(now).toISOString()},
 {id:"child",source:"claude",tokens:20,parentId:"root",updatedAt:new Date(now).toISOString()},
 {id:"other",source:"copilot",tokens:900,parentId:null,updatedAt:new Date(now).toISOString()}] as Snapshot["sessions"];
 assert.equal(observedUsage(snapshot,"claude").tokens,120);
 snapshot.sessions[0].tokens=160;assert.equal(observedUsage(snapshot,"claude").tokens,160);
 assert.equal(observedUsage(snapshot,"claude").chats,2);
 assert.equal("capacity" in claudeFreePolicy,false);assert.match(claudeFreePolicy.text,/varies with demand/);
 });
