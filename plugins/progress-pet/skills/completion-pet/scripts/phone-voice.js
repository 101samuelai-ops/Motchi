/* Phone input only. Silence output prevents microphone feedback. */
class MotchiRecorder extends AudioWorkletProcessor {
  process(inputs,outputs) {
    const channel=inputs[0]?.[0];
    if(channel)this.port.postMessage(channel.slice());
    for(const output of outputs)for(const channel of output)channel.fill(0);
    return true;
  }
}
registerProcessor('motchi-recorder',MotchiRecorder);
