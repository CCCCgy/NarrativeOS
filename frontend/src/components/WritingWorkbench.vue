
<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, nextTick, watch } from "vue";

const props = defineProps<{ composing: boolean; chapterId: string; showTools: boolean; assistantOpen?: boolean }>();
const outline = ref(true);
const assistant = ref(props.assistantOpen ?? false);
const toolsOpen = computed({ get: () => props.showTools, set: open => emit("update:showTools", open) });
const emit = defineEmits<{ returnEditor: []; "update:showTools": [open: boolean] }>();

watch(() => props.chapterId, () => { if (narrow.value) outline.value = false; });
const narrow = ref(false);
let media: MediaQueryList | undefined;
const root = ref<HTMLElement>();
const outlineButton = ref<HTMLButtonElement>();
const assistantButton = ref<HTMLButtonElement>();

function updateViewport() {
  narrow.value = media?.matches ?? false;
  outline.value = !narrow.value;
}
onMounted(() => {
  media = window.matchMedia?.("(max-width: 1040px)");
  updateViewport();
  if (narrow.value) outline.value = false;
  media?.addEventListener("change", updateViewport);
});
onBeforeUnmount(() => media?.removeEventListener("change", updateViewport));

async function toggle(panel: "outline" | "assistant") {
  const state = panel === "outline" ? outline : assistant;
  state.value = !state.value;
  if (state.value) {
    toolsOpen.value = false;
    if (narrow.value) (panel === "outline" ? assistant : outline).value = false;
  } else {
    await nextTick();
    emit("returnEditor");
  }
}
function toggleTools() {
  toolsOpen.value = !toolsOpen.value;
  if (toolsOpen.value) {
    assistant.value = false;
    if (narrow.value) outline.value = false;
  }
  else void nextTick(() => emit("returnEditor"));
}
function escape(event: KeyboardEvent) {
  if (event.isComposing || props.composing || event.defaultPrevented) return;
  if (toolsOpen.value) toggleTools();
  else if (assistant.value) void toggle("assistant");
  else if (outline.value && narrow.value) void toggle("outline");
  else return;
  event.preventDefault();
}
const columns = computed(() => ({ "with-outline": outline.value, "with-assistant": assistant.value }));
</script>

<template>
  <div ref="root" class="writing-workbench" :class="columns" @keydown.esc="escape">
    <header class="workbench-header">
      <button ref="outlineButton" type="button" class="button button-secondary" :aria-expanded="outline"
        aria-controls="workbench-outline" @pointerdown.prevent @click="toggle('outline')">章节目录</button>
      <div class="workbench-location"><slot name="location" /></div>
      <button type="button" class="button button-secondary" :aria-expanded="toolsOpen" aria-controls="workbench-tools" @click="toggleTools">写作工具</button>
      <button ref="assistantButton" type="button" class="button button-secondary" :aria-expanded="assistant"
        aria-controls="workbench-assistant" @pointerdown.prevent @click="toggle('assistant')">AI 助手</button>
    </header>
    <div class="workbench-columns" :class="columns">
      <aside v-show="toolsOpen" id="workbench-tools" aria-label="写作工具">
        <button type="button" class="button button-secondary" @click="toggleTools">关闭写作工具</button>
        <slot name="tools" />
      </aside>
      <aside v-show="outline" id="workbench-outline" class="workbench-outline" aria-label="章节目录">
        <button v-if="narrow" type="button" class="button button-secondary workbench-close"
          aria-label="关闭章节目录" @click="toggle('outline')">关闭</button>
        <div id="workbench-outline-slot"></div>
      </aside>
      <div class="workbench-main">
        <slot />
        <div id="workbench-prose-slot"></div>
      </div>
      <aside v-show="assistant" id="workbench-assistant" class="workbench-assistant" aria-label="AI 助手">
        <button v-if="narrow" type="button" class="button button-secondary workbench-close"
          aria-label="关闭 AI 助手" @click="toggle('assistant')">关闭</button>
        <div id="workbench-assistant-slot"></div>
      </aside>
    </div>
  </div>
</template>
