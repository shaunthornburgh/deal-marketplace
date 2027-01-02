<script setup lang="ts">
import type { AnalysisScenario, DealAnalysis } from '~/composables/useDeals'

const props = defineProps<{ analysis: DealAnalysis, dealId: string }>()
const { analysisPdfSrc } = useDeals()

const tabs = computed(() =>
  props.analysis.scenarios.map((scenario, index) => ({ label: scenario.name, value: String(index), scenario })),
)

function hasComps(scenario: AnalysisScenario) {
  return scenario.comps !== null && scenario.comps.rows.length > 0
}
</script>

<template>
  <section aria-labelledby="scenarios-heading">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <h2 id="scenarios-heading" class="text-lg font-semibold text-highlighted">Scenarios</h2>
      <UButton
        :to="analysisPdfSrc(dealId)"
        external
        download
        color="neutral"
        variant="outline"
        icon="i-lucide-file-down"
        label="Download PDF"
      />
    </div>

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

    <section v-if="analysis.notes" aria-labelledby="analysis-notes-heading" class="mt-4">
      <h3 id="analysis-notes-heading" class="text-sm font-medium text-muted">Notes</h3>
      <p class="mt-2 whitespace-pre-line text-default">{{ analysis.notes }}</p>
    </section>
  </section>
</template>
