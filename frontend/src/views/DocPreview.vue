<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, nextTick, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { renderAsync } from 'docx-preview'
import api from '@/api'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const router = useRouter()
const isAdmin = computed(() => route.path.startsWith('/admin'))
const backPath = computed(() => (isAdmin.value ? '/admin/docs' : '/docs'))
const doc = ref<any>(null)
const loading = ref(true)
const err = ref('')
const renderErr = ref('')

const docxEl = ref<HTMLElement | null>(null)
let docxBlobUrl = ''

// PDF 直连地址：iframe 流式加载（浏览器支持 Range 边下边看），管理员带登录 token，游客不带
// preview=1 时后端优先返回转换出的 PDF（docx 文档也以 PDF 预览，渲染最稳定）
const fileUrl = computed(() => {
  const base = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')
  const params = new URLSearchParams()
  const token = localStorage.getItem('cd_token')
  if (token) params.set('token', token)
  if (doc.value?.preview_ext === 'pdf') params.set('preview', '1')
  const qs = params.toString()
  return `${base}/api/v1/documents/${route.params.id}/file${qs ? `?${qs}` : ''}`
})

async function renderDocx(blob: Blob) {
  if (!docxEl.value) return
  try {
    // 加 60s 超时兜底：复杂/含图 docx 渲染慢或异常时，避免界面一直停留在加载态
    await Promise.race([
      renderAsync(blob, docxEl.value, undefined, {
        className: 'docx-wrapper',
        inWrapper: true,
        breakPages: true,
        ignoreLastRenderedPageBreak: false,
        experimental: true
      }),
      new Promise((_, reject) => setTimeout(() => reject(new Error('render-timeout')), 60000))
    ])
  } catch (e) {
    renderErr.value = '该文档无法在线渲染，请下载后查看'
  }
}

onMounted(async () => {
  // 全屏预览时锁定背景滚动，避免页面背后滚动干扰
  document.body.style.overflow = 'hidden'
  try {
    // 使用带登录态的 api 获取元数据：游客看已发布版本，管理员看当前版本
    const meta = (await api.get(`/documents/${route.params.id}/preview`)).data
    doc.value = meta
    // PDF 走 iframe 直连流式加载；无转换 PDF 的 docx 才需要拉 blob 用 docx-preview 兜底
    if (meta.preview_ext !== 'pdf') {
      // 先结束 loading 让 docx 容器挂载到 DOM，再拉取并渲染，否则 renderDocx 拿不到 docxEl 会被跳过
      loading.value = false
      await nextTick()
      const res = await api.get(`/documents/${route.params.id}/file`, { responseType: 'blob', timeout: 0 })
      await renderDocx(res.data)
      return
    }
  } catch (e: any) {
    err.value = e.message || '加载失败'
  }
  loading.value = false
})

onBeforeUnmount(() => {
  document.body.style.overflow = ''
  if (docxBlobUrl) URL.revokeObjectURL(docxBlobUrl)
})
</script>

<template>
  <div class="preview-full">
    <header class="pv-bar">
      <button class="pv-back" @click="router.push(backPath)">← 返回文档列表</button>
      <span v-if="!loading && !err && doc" class="badge badge-gray pv-badge">只读预览</span>
    </header>

    <div class="pv-body">
      <div v-if="loading" class="pv-empty">加载中…</div>
      <div v-else-if="err" class="pv-empty"><div class="big"><AppIcon name="doc" :size="40" /></div>{{ err }}</div>

      <!-- PDF 内嵌预览，占满整个内容区 -->
      <iframe v-else-if="doc.preview_ext === 'pdf'" class="pdf-frame" :src="fileUrl" title="PDF 预览"></iframe>

      <!-- Word 真实排版渲染 -->
      <div v-else-if="renderErr" class="pv-empty"><div class="big"><AppIcon name="doc" :size="40" /></div>{{ renderErr }}</div>
      <div v-else class="docx-stage"><div ref="docxEl" class="docx-host"></div></div>
    </div>
  </div>
</template>

<style scoped>
.preview-full {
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
.pv-badge { flex: none; margin-left: auto; }
.pv-body { flex: 1; min-height: 0; display: flex; flex-direction: column; background: #525659; }
.pdf-frame { flex: 1; width: 100%; min-height: 0; border: none; display: block; background: #525659; }
.docx-stage { flex: 1; min-height: 0; overflow: auto; padding: 28px; background: #eef1f5; }
.docx-host { max-width: 860px; margin: 0 auto; background: #fff; box-shadow: var(--shadow-lg); border-radius: 4px; }
.pv-empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px; background: #fff; color: var(--sub); }
.pv-empty .big { margin-bottom: 12px; }
@media (max-width: 768px) {
  .pv-bar { height: 54px; padding: 0 12px; gap: 10px; }
  .pv-back { height: 34px; padding: 0 12px; font-size: 13px; }
  .docx-stage { padding: 12px; }
}
</style>
