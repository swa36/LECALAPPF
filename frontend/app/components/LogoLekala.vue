<script setup lang="ts">
withDefaults(defineProps<{ height?: number }>(), { height: 40 })
</script>

<template>
  <svg
    class="logo-lekala"
    xmlns="http://www.w3.org/2000/svg"
    viewBox="0 0 384 92"
    :width="height * 384 / 92"
    :height="height"
    role="img"
    aria-label="LEKALA PPF"
  >
    <!-- Надпись LEKALA восстановлена по контурам фирменного PNG. -->
    <g fill="currentColor" fill-rule="evenodd">
      <path d="M0 26h12v28h23v10H0z M35 26h32v10H47v4h20v10H47v4h20v10H35z" />
      <path d="M72 26h12v13l9-13h14L94 43l14 21H93L84 51v13H72z" />
      <path d="M118 26h19l12 38h-13l-1-4h-14l-1 4h-13z M124 50h8l-4-13z" />
      <path d="M150 26h12v28h23v10h-35z" />
      <path d="M192 26h20l11 38h-13l-1-4h-14l-1 4h-13z M198 50h8l-4-13z" />
    </g>
    <g fill="rgb(var(--v-theme-primary))" fill-rule="evenodd">
      <path d="M0 0h30v13H13v11H0z M64 0h37v13H64z M135 0h38v13h-38z M207 0h31v30h-13V13h-18z" />
      <path d="M224 63h13v16h18v13h-31z M287 79h36v13h-36z M356 26h28v31h-12V39h-16z M372 63h12v29h-28V79h16z" />
      <path d="M241 26h26c7 0 12 4 12 12s-5 12-12 12h-13v14h-13z M254 36v5h10c2 0 3-1 3-3s-1-2-3-2z" />
      <path d="M281 26h26c7 0 12 4 12 12s-5 12-12 12h-13v14h-13z M294 36v5h10c2 0 3-1 3-3s-1-2-3-2z" />
      <path d="M321 26h33v13h-20v4h20v10h-20v11h-13z" />
    </g>
    <text
      x="0"
      y="85"
      fill="rgb(var(--v-theme-muted))"
      font-family="'Montserrat Variable', 'Montserrat', sans-serif"
      font-size="15"
      font-weight="800"
      textLength="214"
      lengthAdjust="spacingAndGlyphs"
    >ЛЕКАЛА ПЛЕНКИ ДЛЯ АВТО</text>
  </svg>
</template>

<style scoped>
.logo-lekala {
  display: block;
}
</style>
