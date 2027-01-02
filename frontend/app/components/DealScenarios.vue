<script setup lang="ts">
import type { AnalysisScenario, DealAnalysis } from '~/composables/useDeals'

const props = defineProps<{ analysis: DealAnalysis }>()

const tabs = computed(() =>
  props.analysis.scenarios.map((scenario, index) => ({ label: scenario.name, value: String(index), scenario })),
)

function hasComps(scenario: AnalysisScenario) {
  return scenario.comps !== null && scenario.comps.rows.length > 0
}
</script>

<template>
  <section aria-labelledby="scenarios-heading">
    <h2 id="scenarios-heading" class="text-lg font-semibold text-highlighted">Scenarios</h2>

    <UCard v-if="analysis.scenarios.length === 1" class="mt-3">
      <DealScenario :scenario="analysis.scenarios[0]!" heading-id="scenario-0" :has-comps="hasComps(analysis.scenarios[0]!)" with-heading />
    </UCard>

    <UTabs v-else :items="tabs" default-value="0" variant="link" class="mt-3" :ui="{ list: 'overflow-x-auto' }">
      <template #content="{ item }">
        <UCard class="mt-3">
          <DealScenario :scenario="item.scenario" :heading-id="`scenario-${item.value}`" :has-comps="hasComps(item.scenario)" />
        </UCard>
      </template>
    </UTabs>
  </section>
</template>
