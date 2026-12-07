<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '@/api'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const router = useRouter()
const loading = ref(true)
const err = ref('')
const saved = ref(false)

let editor: any = null

// 动态加载 OnlyOffice 前端 SDK（同源经 nginx 反代 /oo 子路径）
function loadScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const w = window as any
    if (w.DocsAPI) return resolve()
    const s = document.createElement('script')
    s.src = src
    s.onload = () => resolve()
    s.onerror = () => reject(new Error('编辑器脚本加载失败'))
    document.head.appendChild(s)
  })
}

onMounted(async () => {
  document.body.style.overflow = 'hidden'
  try {
    await loadScript('/oo/web-apps/apps/api/documents/api.js')
    const { data: config } = await api.get(`/onlyoffice/documents/${route.params.id}/editor-config`)
    const DocEditor = (window as any).DocsAPI?.DocEditor
    if (!DocEditor) throw new Error('编辑器脚本未正确加载，请确认 OnlyOffice 服务已启动')
    // 事件须通过 config.events 传入（OnlyOffice 官方用法），而非 editor.on()
    config.events = {
      onDocumentStateChange: (e: any) => {
        // data: true=有未保存更改，false=已保存
        if (e) saved.value = e.data === false
      }
    }
    editor = new DocEditor('oo-editor', config)
    loading.value = false
  } catch (e: any) {
    err.value = e.message || '编辑器加载失败'
    loading.value = false
  }
})

onBeforeUnmount(() => {
  document.body.style.overflow = ''
  if (editor) {
    try { editor.destroyEditor() } catch { /* ignore */ }
    editor = null
  }
})

function back() { router.push('/admin/docs') }
</script>

<template>
  <div class="editor-full">
    <header class="pv-bar">
      <button class="pv-back" @click="back">← 返回文档管理</button>
      <span v-if="saved" class="badge badge-green" style="margin-left:auto">已保存</span>
      <span class="badge badge-blue">在线编辑</span>
    </header>

    <div class="pv-body">
      <div v-if="loading" class="pv-empty">加载编辑器中…</div>
      <div v-else-if="err" class="pv-empty">
        <div class="big"><AppIcon name="doc" :size="40" /></div>
        <div>{{ err }}</div>
        <p style="color:var(--muted);font-size:13px;margin-top:6px">请确认 OnlyOffice 服务已启动，稍后重试</p>
      </div>
      <div v-show="!loading && !err" id="oo-editor" class="oo-host"></div>
    </div>
  </div>
</template>

<style scoped>
.editor-full {
  position: fixed; inset: 0; z-index: 200;
  display: flex; flex-direction: column;
  background: #fff;
}
.pv-bar {
  flex: none; display: flex; align-items: center; gap: 14px;
  height: 60px; padding: 0 20px;
  background: #fff; border-bottom: 1px solid var(--border);
  box-shadow: var(--shadow-xs);
}
.pv-back {
  display: inline-flex; align-items: center; gap: 6px;
  height: 36px; padding: 0 14px; border-radius: 9px;
  border: 1px solid var(--border-strong); background: #fff; color: var(--text-2);
  font-size: 13.5px; font-family: inherit; cursor: pointer; flex: none;
  transition: all var(--dur) var(--ease);
}
.pv-back:hover { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.pv-body { flex: 1; min-height: 0; display: flex; flex-direction: column; background: #fff; }
.oo-host { flex: 1; min-height: 0; }
.pv-empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; color: var(--sub); }
.pv-empty .big { margin-bottom: 12px; }
@media (max-width: 768px) {
  .pv-bar { height: 54px; padding: 0 12px; gap: 10px; }
  .pv-back { height: 34px; padding: 0 12px; font-size: 13px; }
}
</style>
