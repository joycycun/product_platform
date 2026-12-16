<script setup>
// Static contours share a viewBox so the wave scales with the panel.
const contours = Array.from({ length: 56 }, (_, i) => {
  const t = i / 55;
  return `M-20 ${155 + 42 * t} C110 ${130 - 68 * t} 173 ${304 - 222 * t} 313 ${128 + 86 * t}
    S510 ${-16 + 360 * t} 625 ${110 + 40 * t} S770 ${222 - 351 * t} 875 ${65 + 177 * t}`;
});
</script>
<template>
  <svg class="signal-wave" viewBox="0 0 800 280" preserveAspectRatio="none" aria-hidden="true">
    <defs>
      <linearGradient id="wave-ink">
        <stop stop-color="#b3c9ff" stop-opacity="0" />
        <stop offset=".27" stop-color="#9fbfff" stop-opacity=".52" />
        <stop offset=".54" stop-color="#75eaff" />
        <stop offset=".84" stop-color="#f0fcff" />
        <stop offset="1" stop-color="#83c5ff" />
      </linearGradient>
      <pattern id="matrix" width="19" height="19" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r=".82" fill="white" opacity=".24" />
      </pattern>
    </defs>
    <rect x="270" width="530" height="280" fill="url(#matrix)" />
    <g fill="none" stroke="url(#wave-ink)">
      <path
        v-for="(d, i) in contours"
        :key="i"
        :d="d"
        :opacity="0.33 + 0.45 * Math.abs(i / 27.5 - 1)"
        stroke-width=".85"
      />
    </g>
    <g
      v-for="(point, i) in [
        [313, 128],
        [625, 150],
        [490, 60],
        [730, 202],
      ]"
      :key="i"
      :transform="`translate(${point})`"
    >
      <path d="M0 -110V0" stroke="white" opacity=".38" stroke-dasharray="2 4" />
      <circle r="8" fill="#bcf6ff" opacity=".19" />
      <circle r="3" fill="white" />
    </g>
  </svg>
</template>
