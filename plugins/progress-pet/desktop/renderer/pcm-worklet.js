class MotchiPCM extends AudioWorkletProcessor {
  constructor(){super();this.phase=0;this.sum=0;this.count=0;this.buffer=new Int16Array(1600);this.index=0;}
  process(inputs,outputs){
    const input=inputs[0]?.[0];if(!input)return true;
    for(const sample of input){
      this.sum+=sample;this.count++;this.phase+=16000;
      if(this.phase>=sampleRate){
        const value=Math.max(-1,Math.min(1,this.sum/this.count));
        this.buffer[this.index++]=Math.round(value*32767);this.sum=0;this.count=0;this.phase-=sampleRate;
        if(this.index===this.buffer.length){this.port.postMessage(this.buffer.buffer,[this.buffer.buffer]);this.buffer=new Int16Array(1600);this.index=0;}
      }
    }
    for(const output of outputs)for(const channel of output)channel.fill(0);
    return true;
  }
}
registerProcessor('motchi-pcm',MotchiPCM);
