<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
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
const fileUrl = computed(() => {
  const base = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')
  const token = localStorage.getItem('cd_token')
  return `${base}/api/v1/documents/${route.params.id}/file${token ? `?token=${encodeURIComponent(token)}` : ''}`
})

async function renderDocx(blob: Blob) {
  if (!docxEl.value) return
  try {
    await renderAsync(blob, docxEl.value, undefined, {
      className: 'docx-wrapper',
      inWrapper: true,
      breakPages: true,
      ignoreLastRenderedPageBreak: false,
      experimental: true
    })
  } catch (e) {
    renderErr.value = '该文档无法渲染，请下载后查看'
  }
}

onMounted(async () => {
  try {
    // 使用带登录态的 api 获取元数据：游客看已发布版本，管理员看当前版本
    const meta = (await api.get(`/documents/${route.params.id}/preview`)).data
    doc.value = meta
    // PDF 走 iframe 直连流式加载（不在这里下载）；历史 docx 才需要拉 blob 渲染
    if (meta.ext !== 'pdf') {
      const res = await api.get(`/documents/${route.params.id}/file`, { responseType: 'blob', timeout: 0 })
      await renderDocx(res.data)
    }
  } catch (e: any) {
    err.value = e.message || '加载失败'
  } finally {
    loading.value = false
  }
})

onBeforeUnmount(() => {
  if (docxBlobUrl) URL.revokeObjectURL(docxBlobUrl)
})
</script>

<template>
  <div class="page-anim">
    <button class="back" @click="router.push(backPath)">← 返回文档列表</button>

    <div v-if="loading" class="empty">加载中…</div>
    <div v-else-if="err" class="empty"><div class="big"><AppIcon name="doc" :size="40" /></div>{{ err }}</div>

    <div v-else class="card preview-card">
      <div class="head">
        <div class="doc-ico">{{ doc.ext.toUpperCase() }}</div>
        <div>
          <h2>{{ doc.title }}</h2>
          <div class="sub">{{ doc.summary || '装修资料文档' }} · 版本 v{{ doc.version }} · {{ new Date(doc.updated_at).toLocaleDateString('zh-CN') }}</div>
        </div>
      </div>

      <div class="body">
        <!-- PDF 内嵌预览 -->
        <iframe v-if="doc.ext === 'pdf'" class="pdf-frame" :src="fileUrl" title="PDF 预览"></iframe>

        <!-- Word 真实排版渲染 -->
        <div v-else-if="renderErr" class="empty"><div class="big"><AppIcon name="doc" :size="40" /></div>{{ renderErr }}</div>
        <div v-else class="docx-stage"><div ref="docxEl" class="docx-host"></div></div>
      </div>

      <div class="note">只读预览{{ isAdmin ? '' : ' · 原始文件仅管理员可下载' }}</div>
    </div>
  </div>
</template>

<style scoped>
.back { color: var(--primary); font-size: 14px; border: none; background: none; cursor: pointer; margin-bottom: 16px; }
.back:hover { text-decoration: underline; }
.preview-card { overflow: hidden; }
.head { display: flex; align-items: center; gap: 16px; padding: 22px 26px; border-bottom: 1px solid var(--border); }
.doc-ico { width: 50px; height: 50px; border-radius: 12px; background: var(--primary-soft); color: var(--primary); font-weight: 700; font-size: 12px; display: flex; align-items: center; justify-content: center; }
.head h2 { font-size: 20px; }
.sub { color: var(--sub); font-size: 13px; margin-top: 6px; }
.body { padding: 0; background: var(--bg-soft); min-height: 420px; }
.pdf-frame { width: 100%; height: 78vh; border: none; display: block; background: #525659; }
.docx-stage { padding: 24px; overflow: auto; }
.docx-host { max-width: 820px; margin: 0 auto; background: #fff; box-shadow: var(--shadow-md); }
.note { padding: 14px 26px; background: var(--bg-soft); color: var(--sub); font-size: 12.5px; border-top: 1px solid var(--border); }
@media (max-width: 768px) {
  .back { margin-bottom: 12px; }
  .head { padding: 16px; gap: 12px; }
  .doc-ico { width: 42px; height: 42px; font-size: 10px; }
  .head h2 { font-size: 17px; }
  .sub { font-size: 12px; }
  .docx-stage { padding: 8px; }
  .note { padding: 12px 16px; }
}
</style>
