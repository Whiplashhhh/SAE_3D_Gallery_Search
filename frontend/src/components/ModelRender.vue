<script setup lang="ts">
import { ref, watch } from 'vue'
import { imageUrl } from '../services/galleryApi'

/**
 * Image rendue par Blender (Lot A) : la vignette ou une vue du modèle.
 * Si elle n'existe pas (fiche de démonstration, rendu manquant), affiche le
 * contenu du slot à la place.
 */
defineOptions({ inheritAttrs: false })

const props = defineProps<{ modelId: string; nom: string; alt: string }>()
const absente = ref(false)

watch(
  () => [props.modelId, props.nom],
  () => {
    absente.value = false
  },
)
</script>

<template>
  <img
    v-if="!absente"
    v-bind="$attrs"
    class="model-render"
    :src="imageUrl(modelId, nom)"
    :alt="alt"
    loading="lazy"
    @error="absente = true"
  />
  <slot v-else />
</template>
