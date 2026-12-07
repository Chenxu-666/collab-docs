<script setup lang="ts">
import { onMounted, onBeforeUnmount, nextTick, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '@/api'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const router = useRouter()
const loading = ref(true)
const err = ref('')
const docTitle = ref('')

let docEditor: any = null
let scriptEl: HTMLScriptElement | null = null

function loadScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = src
    s.async = true
    s.onload = () => resolve()
    s.onerror = () => reject(new Error('编辑器脚本加载失败，请检查 OnlyOffice 服务地址'))
    document.head.appendChild(s)
    scriptEl = s
  })
}

onMounted(async () => {
  // 全屏编辑时锁定背景滚动，避免页面背后滚动干扰
  document.body.style.overflow = 'hidden'
  try {
    const { data } = await api.get(`/onlyoffice/documents/${route.params.id}/editor-config`)
    docTitle.value = data.doc?.name || ''
    if (!data.available) {
      err.value = '未启用在线编辑：请在服务器部署 OnlyOffice 服务并在环境变量中配置 ONLYOFFICE_URL'
      return
    }
    await loadScript(`${data.onlyoffice_url}/web-apps/apps/api/documents/api.js`)
    const DocsAPI = (window as any).DocsAPI
    if (!DocsAPI) throw new Error('编辑器接口加载失败')
    // 先让容器可见（OnlyOffice 需要容器有实际尺寸），再实例化编辑器
    loading.value = false
    await nextTick()
    docEditor = new DocsAPI.DocEditor('oo-editor', data.config)
  } catch (e: any) {
    err.value = e?.message || '加载失败'
  } finally {
    loading.value = false
  }
})

onBeforeUnmount(() => {
  document.body.style.overflow = ''
  if (docEditor) {
    try { docEditor.destroyEditor() } catch { /* ignore */ }
    docEditor = null
  }
  if (scriptEl) scriptEl.remove()
})
</script>

<template>
  <div class="editor-full">
    <header class="ed-bar">
      <button class="ed-back" @click="router.push('/admin/docs')">← 返回文档列表</button>
      <span v-if="docTitle" class="ed-title">{{ docTitle }}</span>
      <span v-if="!loading && !err" class="badge badge-blue ed-badge">在线编辑</span>
    </header>

    <div class="ed-body">
      <div v-if="loading" class="ed-empty">正在加载编辑器…</div>
      <div v-else-if="err" class="ed-empty">
        <div class="big"><AppIcon name="edit" :size="40" /></div>
        <div>{{ err }}</div>
        <button class="btn btn-soft" style="margin-top:16px" @click="router.push('/admin/docs')">返回文档列表</button>
      </div>
      <div v-show="!loading && !err" id="oo-editor" class="ed-frame"></div>
    </div>
  </div>
</template>

<style scoped>
.editor-full {
  position: fixed; inset: 0; z-index: 200;
  display: flex; flex-direction: column;
  background: #fff;
}
.ed-bar {
  flex: none; display: flex; align-items: center; gap: 14px;
  height: 60px; padding: 0 20px;
  background: #fff; border-bottom: 1px solid var(--border);
  box-shadow: var(--shadow-xs);
}
.ed-back {
  display: inline-flex; align-items: center; gap: 6px;
  height: 36px; padding: 0 14px; border-radius: 9px;
  border: 1px solid var(--border-strong); background: #fff; color: var(--text-2);
  font-size: 13.5px; font-family: inherit; cursor: pointer; flex: none;
  transition: all var(--dur) var(--ease);
}
.ed-back:hover { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.ed-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-2); font-size: 14px; }
.ed-badge { flex: none; }
.ed-body { flex: 1; min-height: 0; display: flex; flex-direction: column; background: #f2f5f9; }
.ed-frame { flex: 1; width: 100%; min-height: 0; }
.ed-empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; background: #fff; color: var(--sub); text-align: center; padding: 24px; }
.ed-empty .big { margin-bottom: 12px; }
@media (max-width: 768px) {
  .ed-bar { height: 54px; padding: 0 12px; gap: 10px; }
  .ed-back { height: 34px; padding: 0 12px; font-size: 13px; }
  .ed-title { display: none; }
}
</style>
