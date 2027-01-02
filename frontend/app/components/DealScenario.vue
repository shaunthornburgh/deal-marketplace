<script setup lang="ts">
import type { AnalysisScenario } from '~/composables/useDeals'

const props = defineProps<{ scenario: AnalysisScenario, headingId: string, hasComps: boolean, withHeading?: boolean }>()

const prose = computed(() => [
  { key: 'narrative', label: 'Narrative', text: props.scenario.narrative },
  { key: 'exit-logic', label: 'Exit logic', text: props.scenario.exit_logic },
  { key: 'methodology', label: 'Methodology', text: props.scenario.methodology },
])
</script>

<template>
  <!-- Every value is analyst-supplied text: interpolation only, never v-html. -->
  <div class="space-y-6 break-words">
    <h3 :id="headingId" :class="withHeading ? 'text-base font-semibold text-highlighted' : 'sr-only'">{{ scenario.name }}</h3>
    <p v-if="scenario.summary" class="whitespace-pre-line text-default">{{ scenario.summary }}</p>

    <section v-if="scenario.metrics.length" :aria-labelledby="`${headingId}-metrics`">
      <h4 :id="`${headingId}-metrics`" class="text-sm font-medium text-muted">Key metrics</h4>
      <dl class="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <div v-for="(row, i) in scenario.metrics" :key="i" class="rounded-md border border-default p-3">
          <dt class="text-sm text-muted">{{ row.label }}</dt>
          <dd class="mt-1 text-xl font-semibold text-highlighted tabular-nums">{{ row.value }}</dd>
        </div>
      </dl>
    </section>

    <section v-if="scenario.inputs.length" :aria-labelledby="`${headingId}-inputs`">
      <h4 :id="`${headingId}-inputs`" class="text-sm font-medium text-muted">Inputs</h4>
      <dl class="mt-2 divide-y divide-default">
        <div v-for="(row, i) in scenario.inputs" :key="i" class="flex flex-wrap justify-between gap-x-4 py-2">
          <dt class="text-default">{{ row.label }}</dt>
          <dd class="font-medium text-highlighted tabular-nums">{{ row.value }}</dd>
        </div>
      </dl>
    </section>

    <template v-for="part in prose" :key="part.key">
      <section v-if="part.text" :aria-labelledby="`${headingId}-${part.key}`">
        <h4 :id="`${headingId}-${part.key}`" class="text-sm font-medium text-muted">{{ part.label }}</h4>
        <p class="mt-2 whitespace-pre-line text-default">{{ part.text }}</p>
      </section>
    </template>

    <section v-if="scenario.assumptions.length" :aria-labelledby="`${headingId}-assumptions`">
      <h4 :id="`${headingId}-assumptions`" class="text-sm font-medium text-muted">Assumptions</h4>
      <ul class="mt-2 list-disc space-y-1 ps-5 text-default">
        <li v-for="(item, i) in scenario.assumptions" :key="i">{{ item }}</li>
      </ul>
    </section>

    <section v-if="scenario.risks.length" :aria-labelledby="`${headingId}-risks`">
      <h4 :id="`${headingId}-risks`" class="text-sm font-medium text-muted">Risks</h4>
      <ul class="mt-2 list-disc space-y-1 ps-5 text-default">
        <li v-for="(item, i) in scenario.risks" :key="i">{{ item }}</li>
      </ul>
    </section>

    <section v-if="hasComps && scenario.comps" :aria-labelledby="`${headingId}-comps`">
      <h4 :id="`${headingId}-comps`" class="text-sm font-medium text-muted">Comparables</h4>
      <div class="mt-2 overflow-x-auto rounded-md border border-default" tabindex="0" :aria-labelledby="`${headingId}-comps`">
        <table class="min-w-full text-sm">
          <caption class="sr-only">Comparables for {{ scenario.name }}</caption>
          <thead class="bg-elevated">
            <tr>
              <th v-for="(column, i) in scenario.comps.columns" :key="i" scope="col" class="whitespace-nowrap px-3 py-2 text-start font-medium text-highlighted">{{ column }}</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-default">
            <tr v-for="(row, r) in scenario.comps.rows" :key="r">
              <td v-for="(cell, c) in row" :key="c" class="whitespace-nowrap px-3 py-2 text-default tabular-nums">{{ cell }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>
