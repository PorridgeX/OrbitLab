// Orbit Lab adaptation of OrbitChart ui/hitsounds.js @ be39fdcce3e72888ae7a94fcf34ece2ca09b30b2.
// Adds channel gains and routes merged chord contacts through the loudest enabled channel.
"use strict";
// AudioBuffers can be reused across contexts at the same sample rate. Live playback
// and each offline export chunk still have their own gains, voices and mute state.
const hitSampleBanks = new Map();
function createHitAudio() {
  const samples = {
    answer_classic: 0.72,
    judge_classic: 0.28,
    judge_ex_classic: 0.4,
    touch_classic: 0.34,
    break_cheer_classic: 0.53,
    break_judge_classic: 0.48,
    slide_classic: 0.36,
    break_slide_start_classic: 0.19,
    break_slide_cheer_classic: 0.17,
    break_slide_judge_classic: 0.23,
    touch_Hold_riser: 0.56,
    touch_hanabi: 0.7,
  };
  const defaults = {
    enabled: true,
    volume: 85,
    tap: 1, judge: 1, ex: 1, hold: 1, touch: 1, touchhold: 1, slide: 1,
    break: 1, breakslide: 1, firework: 1, preview: 1,
  };
  let prefs = { ...defaults },
    ctx,
    loading,
    master,
    mix,
    groups = {},
    clips = {},
    voices = new Set();
  const latest = new Map();
  function forgetVoice(entry) {
    if (latest.get(entry.slot) === entry) latest.delete(entry.slot);
  }
  function busGain(routes, settings) {
    return Math.max(
      0,
      ...Object.entries(routes).map(([key, gain]) =>
        (settings[key] ?? 0) * gain,
      ),
    );
  }
  function busFor(ev) {
    const key = ev.routes ? JSON.stringify(ev.routes) : ev.group;
    if (!groups[key]) {
      const node = ctx.createGain(),
        routes = {};
      if (ev.routes) {
        for (const [group, level] of Object.entries(ev.routes))
          routes[group] = level / ev.level;
      } else routes[ev.group] = 1;
      node.gain.value = busGain(routes, prefs);
      node.connect(mix);
      groups[key] = { node, routes };
    }
    return groups[key];
  }
  // Levels above unity drive the existing peak shaper; the original range
  // retains its post-shaper taper, including the 100% reference level.
  function setVolume(immediate) {
    const ratio = prefs.volume / 100;
    const levels = [[mix, 0.25 * Math.max(1, ratio)],
      [master, prefs.enabled ? Math.min(1, ratio) ** 1.3 : 0]];
    for (const [node, value] of levels) {
      if (immediate) node.gain.value = value;
      else {
        node.gain.cancelScheduledValues(ctx.currentTime);
        node.gain.setTargetAtTime(value, ctx.currentTime, 0.002);
      }
    }
  }
  function configure(next) {
    const old = prefs;
    prefs = { ...defaults, ...next };
    if (!master) return;
    const now = ctx.currentTime;
    function gain(node, value) {
      node.gain.cancelScheduledValues(now);
      node.gain.setTargetAtTime(value, now, 0.002);
    }
    setVolume(false);
    for (const bus of Object.values(groups))
      gain(bus.node, busGain(bus.routes, prefs));
    for (const v of voices) {
      if (
        v.at < now &&
        !v.sustain &&
        prefs.enabled &&
        busGain(v.bus.routes, prefs) > 0 &&
        (!old.enabled || !busGain(v.bus.routes, old))
      ) {
        try {
          v.node.stop(now);
          forgetVoice(v);
        } catch {}
      }
    }
  }
  async function load(context) {
    if (loading) return loading;
    ctx = context;
    if (!master) {
      master = ctx.createGain();
      // Pass single-note attacks directly. Round only overlapping peaks, without
      // a compressor's lookahead or a release tail that ducks the following hit.
      mix = ctx.createGain();
      const limit = ctx.createWaveShaper();
      const curve = new Float32Array(4097);
      for (let i = 0; i < curve.length; i++) {
        const x = 4 * ((2 * i) / (curve.length - 1) - 1);
        const excess = Math.abs(x) - 0.72;
        curve[i] =
          excess <= 0
            ? x
            : Math.sign(x) * (0.72 + 0.24 * (1 - Math.exp(-excess / 0.24)));
      }
      limit.curve = curve;
      mix.connect(limit);
      limit.connect(master);
      master.connect(ctx.destination);
      setVolume(true);
    }
    const rate = ctx.sampleRate;
    let bank = hitSampleBanks.get(rate);
    if (!bank) {
      bank = Promise.all(
        Object.keys(samples).map(async (name) => {
          const response = await fetch("/ui/sfx/" + name + ".wav");
          if (!response.ok) throw Error("缺少音符音效 " + name);
          const buffer = await context.decodeAudioData(
            await response.arrayBuffer(),
          );
          return [name, buffer];
        }),
      ).then(Object.fromEntries);
      hitSampleBanks.set(rate, bank);
    }
    loading = bank.then(
      (decoded) => {
        clips = decoded;
      },
      (error) => {
        if (hitSampleBanks.get(rate) === bank) hitSampleBanks.delete(rate);
        loading = null;
        throw error;
      },
    );
    return loading;
  }
  function events(notes) {
    const unique = new Map();
    function add(t, name, group, level = 1, end = null) {
      const key = Math.round(t * 1000000) + "/" + name;
      const old = unique.get(key);
      if (!old) unique.set(key, { t, name, group, level, end });
      else {
        // One dry contact for a chord. Either audible family can carry it.
        if (old.group !== group || old.routes) {
          old.routes ??= { [old.group]: old.level };
          old.routes[group] = Math.max(old.routes[group] || 0, level);
        }
        old.level = Math.max(level, old.level);
        if (end !== null) old.end = Math.max(old.end ?? end, end);
      }
    }
    for (const n of notes) {
      if (n.kind === "slide") {
        add(
          n.shoot,
          n.br ? "break_slide_start_classic" : "slide_classic",
          n.br ? "breakslide" : "slide",
        );
        if (n.br) {
          add(n.end, "break_slide_judge_classic", "breakslide");
          add(n.end, "break_slide_cheer_classic", "breakslide");
        }
        continue;
      }
      const inner = n.kind.startsWith("touch");
      const group = n.br ? "break" :
        inner || n.kind === "hold" ? n.kind : n.ex ? "ex" : "tap";
      // The guide marks the written beat once, regardless of which family carries it.
      add(n.t, "answer_classic", group);
      if (n.br) {
        add(n.t, "break_judge_classic", group);
        add(n.t, "break_cheer_classic", group);
      } else if (inner) {
        add(n.t, "touch_classic", group);
      } else if (n.ex) {
        add(n.t, "judge_ex_classic", "ex");
      } else {
        add(n.t, "judge_classic", "judge");
      }
      if (n.kind === "touchhold" && n.end > n.t)
        add(n.t, "touch_Hold_riser", group, 0.75, n.end);
      if (n.end > n.t) {
        add(n.end, "answer_classic", group);
        if (n.kind === "hold") add(n.end, "judge_classic", "judge");
      }
      if (n.firework) add(n.end, "touch_hanabi", "firework");
    }
    return [...unique.values()].sort((a, b) => a.t - b.t);
  }
  function trigger(ev, at, rate, elapsed = 0) {
    const clip = clips[ev.name];
    if (!clip) return;
    const node = ctx.createBufferSource(),
      level = ctx.createGain(),
      sustain = ev.end !== null;
    node.buffer = clip;
    const strength = samples[ev.name] * ev.level;
    level.gain.value = strength;
    node.connect(level);
    const bus = busFor(ev);
    level.connect(bus.node);
    // Only replace the matching layer. EX keeps its separate answer sound,
    // and BREAK retains both judge and cheer. Previews have their own group.
    const exclusive = ev.name === "judge_ex_classic" ||
      ev.name === "touch_hanabi" || ev.name.startsWith("break_");
    const slot = exclusive ? ev.group + "/" + ev.name : null;
    const entry = { node, bus, at, sustain, slot };
    voices.add(entry);
    node.onended = () => {
      voices.delete(entry);
      forgetVoice(entry);
      node.disconnect();
      level.disconnect();
    };
    if (sustain) {
      const seconds = (ev.end - ev.t - elapsed) / rate;
      if (seconds <= 0) {
        node.onended();
        return;
      }
      // The riser follows the hold from beginning to release, including after seeking.
      node.playbackRate.value = (clip.duration * rate) / (ev.end - ev.t);
      const off = (clip.duration * elapsed) / (ev.end - ev.t);
      level.gain.setValueAtTime(
        level.gain.value,
        at + Math.max(0, seconds - 0.015),
      );
      level.gain.linearRampToValueAtTime(0, at + seconds);
      node.start(at, Math.min(clip.duration - 0.0001, Math.max(0, off)));
    } else node.start(at);
    if (slot) {
      // The scheduler queues ahead, so stop at the next attack's audio time.
      latest.get(slot)?.node.stop(at);
      latest.set(slot, entry);
    }
  }
  function stop() {
    latest.clear();
    for (const { node } of voices) {
      try {
        node.stop();
      } catch {}
    }
    voices.clear();
  }
  function audible(ev) {
    return prefs.enabled && busGain(ev.routes || { [ev.group]: 1 }, prefs) > 0;
  }
  return { load, configure, events, trigger, stop, defaults, audible };
}
const HitAudio = createHitAudio();
