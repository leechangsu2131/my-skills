// 마이크 소리를 16kHz 16비트로 바꿔 0.1초씩 내보낸다(실시간 자막용, live.js 가 쓴다).
registerProcessor('mt-pcm', class extends AudioWorkletProcessor {
  constructor() { super(); this.ratio = sampleRate / 16000; this.pos = 0; this.sum = 0; this.count = 0; this.out = new Int16Array(1600); this.n = 0; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0]; if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      this.sum += ch[i]; this.count++; this.pos++;
      if (this.pos < this.ratio) continue;
      this.pos -= this.ratio;
      const v = Math.max(-1, Math.min(1, this.sum / this.count)); this.sum = 0; this.count = 0;
      this.out[this.n++] = v * 32767;
      if (this.n === 1600) { this.port.postMessage(this.out.slice()); this.n = 0; }
    }
    return true;
  }
});
