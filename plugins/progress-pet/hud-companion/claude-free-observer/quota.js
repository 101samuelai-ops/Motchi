/* Independently implemented metadata decoder. See README for protocol references.
 * No conversation content, cookies or credentials leave this page. */
(function(root){
  const max=1048576, decoder=new TextDecoder();
  function fields(bytes){
    if(bytes.length>max)throw Error('Large frame');
    let i=0;const rows=[];
    function variable(){let n=0,k=0;for(;k<8;k++){if(i>=bytes.length)throw Error('Truncated');const b=bytes[i++];n+=(b&127)*2**(7*k);if(!(b&128))return n;}throw Error('Integer overflow');}
    while(i<bytes.length){const tag=variable(),id=Math.floor(tag/8),wire=tag%8;let value;
      if(!id)throw Error('Invalid field');
      if(wire===0)value=variable();
      else if(wire===1){if(i+8>bytes.length)throw Error('Truncated');value=new DataView(bytes.buffer,bytes.byteOffset+i,8).getFloat64(0,true);i+=8;}
      else if(wire===2){const n=variable();if(n>max||i+n>bytes.length)throw Error('Truncated');value=bytes.subarray(i,i+n);i+=n;}
      else if(wire===5){i+=4;if(i>bytes.length)throw Error('Truncated');continue;}
      else throw Error('Unknown wire type');
      rows.push({id,wire,value});
    }return rows;
  }
  const field=(rows,id,wire)=>rows.find(f=>f.id===id&&f.wire===wire)?.value;
  function timeline(bytes){
    const event=field(fields(bytes),1,2);if(!event)return null;
    const limit=field(fields(event),4,2);if(!limit)return null;
    const windows={};
    for(const entry of fields(limit).filter(f=>f.id===13&&f.wire===2)){
      const pair=fields(entry.value),keyBytes=field(pair,1,2),value=field(pair,2,2);
      if(!keyBytes||!value)continue;const key=decoder.decode(keyBytes);if(!['5h','7d'].includes(key))continue;
      const row=fields(value),reset=field(row,2,2);
      windows[key]={status:field(row,1,0)===3?'exceeded_limit':'within_limit',utilization:field(row,3,1),resets_at:reset?field(fields(reset),1,0):null};
    }return {windows};
  }
  function normalize(limit,now=Date.now()/1000){
    const result={};
    for(const key of ['5h','7d']){
      const row=limit?.windows?.[key];if(!row)continue;
      const reset=typeof row.resets_at==='number'?row.resets_at:Date.parse(row.resets_at)/1000;
      const used=['exceeded_limit','MESSAGE_LIMIT_STATUS_EXCEEDED'].includes(row.status)?1:row.utilization;
      if(typeof used!=='number'||!Number.isFinite(used)||used<0||used>1||!Number.isFinite(reset)||reset<=now||reset>now+8*86400)continue;
      result[key]={usedPercent:used*100,resetAt:reset};
    }return result;
  }
  function usage(data,now=Date.now()/1000){
    const result={};
    if(!data||typeof data!=='object'||Array.isArray(data)||data.error)return null;
    for(const [field,key] of [['five_hour','5h'],['seven_day','7d']]){
      const row=data[field],used=row?.utilization,reset=Date.parse(row?.resets_at)/1000;
      if(typeof used!=='number'||!Number.isFinite(used)||used<0||used>100||!Number.isFinite(reset)||reset<=now||reset>now+8*86400)continue;
      result[key]={usedPercent:used,resetAt:reset};
    }return result;
  }
  root.MotchiQuota={fields,timeline,normalize,usage};
  if(typeof module!=='undefined')module.exports=root.MotchiQuota;
})(globalThis);
