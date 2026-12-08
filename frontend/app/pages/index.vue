<script setup lang="ts">
import { SITE } from '~/utils/site'

useSeoMeta({ title: 'Главная' })
</script>

<template>
  <h1>{{ SITE.name }}</h1>
</template>
