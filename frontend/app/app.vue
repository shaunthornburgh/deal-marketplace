<script setup lang="ts">
const { loadFailed } = useAuth()
</script>

<template>
  <div class="min-h-screen bg-gray-50 text-gray-900">
    <NuxtRouteAnnouncer />
    <main v-if="loadFailed" class="mx-auto mt-24 max-w-sm rounded-lg bg-white p-8 text-center shadow-sm">
      <p role="alert">{{ UNEXPECTED_ERROR }}</p>
      <button
        type="button"
        class="mt-4 rounded-md bg-gray-900 px-4 py-2 text-sm font-medium text-white hover:bg-gray-700"
        @click="reloadNuxtApp()"
      >
        Retry
      </button>
    </main>
    <NuxtPage v-else />
  </div>
</template>
