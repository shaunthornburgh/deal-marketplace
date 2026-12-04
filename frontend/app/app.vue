<script setup lang="ts">
const { loadFailed } = useAuth()
</script>

<template>
  <UApp>
    <div class="min-h-screen bg-muted text-default">
      <NuxtRouteAnnouncer />
      <main v-if="loadFailed" class="mx-auto max-w-sm px-4 pt-24">
        <UCard class="text-center">
          <p role="alert">{{ UNEXPECTED_ERROR }}</p>
          <UButton class="mt-4" label="Retry" @click="reloadNuxtApp()" />
        </UCard>
      </main>
      <NuxtPage v-else />
    </div>
  </UApp>
</template>
