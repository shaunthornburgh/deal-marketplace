<script setup lang="ts">
const { loadFailed } = useAuth()
</script>

<template>
  <UApp>
    <NuxtRouteAnnouncer />
    <div v-if="loadFailed" class="min-h-screen bg-muted">
      <main class="mx-auto max-w-sm px-4 pt-24">
        <UCard class="text-center">
          <p role="alert">{{ UNEXPECTED_ERROR }}</p>
          <UButton class="mt-4" label="Retry" @click="reloadNuxtApp()" />
        </UCard>
      </main>
    </div>
    <NuxtLayout v-else>
      <NuxtPage />
    </NuxtLayout>
  </UApp>
</template>
