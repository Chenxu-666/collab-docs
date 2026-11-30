<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import api from '@/api'
import { useUiStore } from '@/stores/ui'
import AppIcon from '@/components/AppIcon.vue'

const router = useRouter()
const ui = useUiStore()

const docs = ref<any[]>([])
const folders = ref<any[]>([])
const q = ref('')
const statusFilter = ref('')
const loading = ref(true)

const showUpload = ref(false)
const upFile = ref<File | null>(null)
const upFolder = ref('')
const uploading = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

const showVer = ref(false)
const versions = ref<any[]>([])
const verDoc = ref<any>(null)

const showEdit = ref(false)
const editDoc = ref<any>(null)
const editTitle = ref('')
const editSummary = ref('')
const editFolder = ref<number | null>(null)

// 文档标签：自由输入 + 复用（输入名称，同名自动复用已有标签，否则新建）
const tags = ref<any[]>([])
const upTagIds = ref<number[]>([])
const upTagInput = ref('')
const editTagIds = ref<number[]>([])
const editTagInput = ref('')

async function loadTags() {
  try { tags.value = (await api.get('/tags')).data } catch { /* ignore */ }
}
function tagName(id: number) { return tags.value.find((t: any) => t.id === id)?.name || '' }

async function addTagByName(name: string, target: number[]) {
  const n = name.trim()
  if (!n) return
  if (n.length > 50) { ui.toast('标签不超过 50 字', 'error'); return }
  let existing = tags.value.find((t: any) => t.name.trim() === n)
  if (existing) {
    if (!target.includes(existing.id)) target.push(existing.id)
    return
  }
  try {
    const { data } = await api.post('/tags', { name: n })
    tags.value.push(data)
    target.push(data.id)
  } catch (e: any) {
    // 并发重名等场景：刷新标签后尝试复用
    await loadTags()
    existing = tags.value.find((t: any) => t.name.trim() === n)
    if (existing && !target.includes(existing.id)) target.push(existing.id)
    else ui.toast(e.message, 'error')
  }
}

function selectTag(id: number, target: number[]) {
  if (!target.includes(id)) target.push(id)
}
function removeTag(id: number, target: number[]) {
  const i = target.indexOf(id)
  if (i >= 0) target.splice(i, 1)
}

function commitUpTag() {
  const raw = upTagInput.value
  upTagInput.value = ''
  raw.split(/[,，、\s]+/).filter(Boolean).forEach(n => addTagByName(n, upTagIds.value))
}
function commitEditTag() {
  const raw = editTagInput.value
  editTagInput.value = ''
  raw.split(/[,，、\s]+/).filter(Boolean).forEach(n => addTagByName(n, editTagIds.value))
}
function onUpTagKeydown(e: KeyboardEvent) {
  if (['Enter', ',', '，', '、'].includes(e.key)) { e.preventDefault(); commitUpTag() }
}
function onEditTagKeydown(e: KeyboardEvent) {
  if (['Enter', ',', '，', '、'].includes(e.key)) { e.preventDefault(); commitEditTag() }
}

const availableUpTags = computed(() => tags.value.filter((t: any) => !upTagIds.value.includes(t.id)))
const availableEditTags = computed(() => tags.value.filter((t: any) => !editTagIds.value.includes(t.id)))

async function load() {
  loading.value = true
  try {
    const { data } = await api.get('/documents', { params: { q: q.value, status: statusFilter.value } })
    docs.value = data
  } catch (e: any) { ui.toast(e.message, 'error') } finally { loading.value = false }
}

onMounted(async () => {
  await load()
  try { folders.value = (await api.get('/documents/folders')).data } catch { /* ignore */ }
  loadTags()
})

function fmtSize(n: number) {
  if (n < 1024) return n + ' B'
  if (n < 1024 * 1024) return (n / 1024).toFixed(0) + ' KB'
  return (n / 1024 / 1024).toFixed(1) + ' MB'
}
function timeOf(t: string) { return new Date(t).toLocaleString('zh-CN', { hour12: false }) }
const statusLabel: Record<string, string> = { draft: '草稿', published: '已发布', archived: '已归档', trashed: '回收站' }
const statusClass: Record<string, string> = { draft: 'badge-gray', published: 'badge-green', archived: 'badge-amber', trashed: 'badge-red' }

function onPickFile(e: Event) {
  const t = e.target as HTMLInputElement
  if (t.files?.length) upFile.value = t.files[0]
}
async function doUpload() {
  if (!upFile.value) { ui.toast('请先选择文件', 'error'); return }
  uploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', upFile.value)
    if (upFolder.value) fd.append('folder_id', upFolder.value)
    if (upTagIds.value.length) fd.append('tag_ids', upTagIds.value.join(','))
    await api.post('/documents', fd, { timeout: 0 })
    ui.toast('上传成功（草稿状态，发布后公开）')
    showUpload.value = false
    upFile.value = null
    upTagIds.value = []
    upTagInput.value = ''
    await load()
  } catch (e: any) { ui.toast(e.message, 'error') } finally { uploading.value = false }
}

async function openVersions(d: any) {
  verDoc.value = d
  showVer.value = true
  try { versions.value = (await api.get(`/documents/${d.id}/versions`)).data } catch { /* ignore */ }
}
async function rollback(v: any) {
  try {
    await api.post(`/documents/${verDoc.value.id}/versions/${v.version_no}/rollback`)
    ui.toast('已回滚（生成新版本）')
    await openVersions(verDoc.value); await load()
  } catch (e: any) { ui.toast(e.message, 'error') }
}
async function download(d: any) {
  try {
    const res = await api.get(`/documents/${d.id}/download`, { responseType: 'blob', timeout: 0 })
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url; a.download = `${d.title}.${d.ext}`; a.click(); URL.revokeObjectURL(url)
    ui.toast('下载成功，已写入审计日志')
  } catch (e: any) { ui.toast(e.message, 'error') }
}

// 替换文档文件：重新上传生成新版本
const repDoc = ref<any>(null)
const repInput = ref<HTMLInputElement | null>(null)
function openReplace(d: any) { repDoc.value = d; repInput.value?.click() }
async function onReplacePick(e: Event) {
  const t = e.target as HTMLInputElement
  const f = t.files?.[0]
  if (!f || !repDoc.value) { t.value = ''; return }
  if (!confirm(`确认用「${f.name}」替换文档「${repDoc.value.title}」？将生成新版本。`)) { t.value = ''; return }
  try {
    const fd = new FormData()
    fd.append('file', f)
    await api.post(`/documents/${repDoc.value.id}/replace`, fd, { timeout: 0 })
    ui.toast(repDoc.value.status === 'published' ? '替换成功，已自动发布新版本' : '替换成功（新版本已生成）')
    await load()
  } catch (e: any) { ui.toast(e.message, 'error') } finally { t.value = ''; repDoc.value = null }
}

async function act(d: any, action: string) {
  const map: Record<string, string> = { publish: '发布', withdraw: '撤回', trash: '删除' }
  if (action === 'trash' && !confirm(`确认删除文档「${d.title}」？删除后进入回收站，用户端将不可见。`)) return
  try {
    const method = action === 'trash' ? 'delete' : 'post'
    const url = action === 'trash' ? `/documents/${d.id}` : `/documents/${d.id}/${action}`
    await api[method](url)
    ui.toast(`${map[action]}成功`)
    await load()
  } catch (e: any) { ui.toast(e.message, 'error') }
}

function openEdit(d: any) {
  editDoc.value = d
  editTitle.value = d.title
  editSummary.value = d.summary || ''
  editFolder.value = d.folder_id
  editTagIds.value = [...(d.tag_ids || [])]
  editTagInput.value = ''
  showEdit.value = true
}
async function saveEdit() {
  try {
    await api.patch(`/documents/${editDoc.value.id}`, { title: editTitle.value, summary: editSummary.value, folder_id: editFolder.value, tag_ids: editTagIds.value })
    ui.toast('已保存')
    showEdit.value = false
    await load()
  } catch (e: any) { ui.toast(e.message, 'error') }
}
</script>

<template>
  <div class="page-anim">
    <div class="page-head">
      <div>
        <h2>文档管理</h2>
        <div class="desc">上传 / 编辑 / 版本 / 发布 / 撤回 / 回收站</div>
      </div>
      <div class="toolbar">
        <button class="btn btn-primary" @click="showUpload = true">＋ 上传文档</button>
      </div>
    </div>

    <div class="card">
      <div class="toolbar" style="padding:14px 18px;border-bottom:1px solid var(--border)">
        <input v-model="q" class="input" style="max-width:220px" placeholder="搜索文档…" @input="load" />
        <select v-model="statusFilter" class="select" style="max-width:140px" @change="load">
          <option value="">全部状态</option>
          <option value="draft">草稿</option>
          <option value="published">已发布</option>
          <option value="archived">已归档</option>
        </select>
      </div>
      <div class="tbl-wrap">
        <table class="tbl">
          <thead>
            <tr><th>文档</th><th class="hide-m">大小</th><th>版本</th><th>状态</th><th class="hide-m">更新时间</th><th style="width:360px">操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="d in docs" :key="d.id">
              <td>
                <div style="display:flex;align-items:center;gap:12px">
                  <span class="file-ico">{{ d.ext.toUpperCase() }}</span>
                  <div>
                    <div style="font-weight:500">{{ d.title }}</div>
                    <div v-if="d.tag_ids?.length" class="doc-tags">
                      <span v-for="id in d.tag_ids" :key="id" class="tag-chip sm">{{ tagName(id) }}</span>
                    </div>
                    <div class="hide-m" style="font-size:12px;color:var(--sub)">{{ d.owner_name || '—' }}</div>
                  </div>
                </div>
              </td>
              <td class="hide-m">{{ fmtSize(d.size) }}</td>
              <td><span class="badge badge-blue">v{{ d.current_version }}</span><span v-if="d.published_version_no" class="badge badge-green" style="margin-left:4px">发布 v{{ d.published_version_no }}</span></td>
              <td><span class="badge" :class="statusClass[d.status]">{{ statusLabel[d.status] }}</span></td>
              <td class="hide-m" style="color:var(--sub)">{{ timeOf(d.updated_at) }}</td>
              <td>
                <div class="ops">
                  <button class="btn btn-soft btn-sm" data-tip="在线阅读文档内容（PDF 在线预览）" @click="router.push(`/admin/docs/${d.id}`)">查看</button>
                  <button class="btn btn-soft btn-sm" data-tip="上传新文件替换正文，生成新版本；已发布则自动发布" @click="openReplace(d)">替换</button>
                  <button class="btn btn-ghost btn-sm" data-tip="编辑标题、摘要、分类、标签" @click="openEdit(d)">信息</button>
                  <button class="btn btn-ghost btn-sm" data-tip="查看历史版本，可回滚到旧版本" @click="openVersions(d)">版本</button>
                  <button class="btn btn-ghost btn-sm" data-tip="下载原始文件到本地" @click="download(d)">下载</button>
                  <button v-if="d.status !== 'published'" class="btn btn-soft btn-sm" data-tip="公开给用户端查看" @click="act(d, 'publish')">发布</button>
                  <button v-else class="btn btn-ghost btn-sm" data-tip="从用户端下架，转回草稿" @click="act(d, 'withdraw')">撤回</button>
                  <button class="btn btn-danger btn-sm" data-tip="移入回收站，用户端不可见" @click="act(d, 'trash')">删除</button>
                </div>
              </td>
            </tr>
            <tr v-if="!loading && !docs.length"><td colspan="6"><div class="empty"><div class="big"><AppIcon name="doc" :size="40" /></div>暂无文档</div></td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <input ref="repInput" type="file" accept=".pdf" style="display:none" @change="onReplacePick" />

    <!-- 上传 -->
    <div v-if="showUpload" class="modal-mask" @click.self="showUpload = false">
      <div class="modal">
        <div class="modal-head"><b>上传文档</b><button class="icon-btn" @click="showUpload = false">✕</button></div>
        <div class="modal-body">
          <div class="up-zone" @click="fileInput?.click()">
            <span class="big"><AppIcon name="doc" :size="34" /></span>
            <div>{{ upFile ? upFile.name : '点击选择文件上传' }}</div>
            <div class="fmt">支持 PDF，单文件 ≤ 100MB</div>
          </div>
          <input ref="fileInput" type="file" accept=".pdf" style="display:none" @change="onPickFile" />
          <div class="field" style="margin-top:16px">
            <label>文档分类</label>
        <select v-model="upFolder" class="select">
          <option value="">未分类</option>
          <option v-for="f in folders" :key="f.id" :value="f.id">{{ f.name }}</option>
        </select>
      </div>
      <div class="field">
        <label>标签（自由输入，回车/逗号添加，自动复用已有）</label>
        <div class="tag-input-wrap">
          <span v-for="id in upTagIds" :key="id" class="tag-chip selected">
            {{ tagName(id) }}<button class="x" @click="removeTag(id, upTagIds)">✕</button>
          </span>
          <input v-model="upTagInput" class="tag-input" placeholder="输入标签，回车或逗号添加"
                 @keydown="onUpTagKeydown" @blur="commitUpTag" />
        </div>
        <div v-if="availableUpTags.length" class="tag-suggest">
          <span class="sug-label">已有标签：</span>
          <button v-for="t in availableUpTags" :key="t.id" class="sug-chip" @click="selectTag(t.id, upTagIds)">＋ {{ t.name }}</button>
        </div>
      </div>
        </div>
        <div class="modal-foot">
          <button class="btn btn-ghost" @click="showUpload = false">取消</button>
          <button class="btn btn-primary" :disabled="uploading || !upFile" @click="doUpload">{{ uploading ? '上传中…' : '确认上传' }}</button>
        </div>
      </div>
    </div>

    <!-- 版本历史 -->
    <div v-if="showVer" class="modal-mask" @click.self="showVer = false">
      <div class="modal">
        <div class="modal-head"><b>版本历史 · {{ verDoc?.title }}</b><button class="icon-btn" @click="showVer = false">✕</button></div>
        <div class="modal-body" style="max-height:380px;overflow-y:auto">
          <div v-for="(v, i) in versions" :key="v.id" style="display:flex;align-items:center;gap:14px;padding:12px 4px;border-bottom:1px dashed var(--border)">
            <span class="badge badge-blue" style="flex:none">v{{ v.version_no }}</span>
            <div style="flex:1;min-width:0">
              <div style="font-weight:500">{{ v.operator_name || '系统' }}</div>
              <div style="font-size:12px;color:var(--sub)">{{ timeOf(v.created_at) }} · {{ fmtSize(v.file_size) }}</div>
            </div>
            <span v-if="i === 0" class="badge badge-green">当前</span>
            <button v-else class="btn btn-ghost btn-sm" @click="rollback(v)">回滚</button>
          </div>
        </div>
        <div class="modal-foot"><button class="btn btn-ghost" @click="showVer = false">关闭</button></div>
      </div>
    </div>

    <!-- 编辑信息 -->
    <div v-if="showEdit" class="modal-mask" @click.self="showEdit = false">
      <div class="modal">
        <div class="modal-head"><b>文档信息</b><button class="icon-btn" @click="showEdit = false">✕</button></div>
        <div class="modal-body">
          <div class="field"><label>标题</label><input v-model="editTitle" class="input" /></div>
          <div class="field"><label>摘要</label><textarea v-model="editSummary" class="textarea" style="min-height:70px"></textarea></div>
          <div class="field"><label>分类</label>
        <select v-model="editFolder" class="select">
          <option :value="null">未分类</option>
          <option v-for="f in folders" :key="f.id" :value="f.id">{{ f.name }}</option>
        </select>
      </div>
      <div class="field"><label>标签</label>
        <div class="tag-input-wrap">
          <span v-for="id in editTagIds" :key="id" class="tag-chip selected">
            {{ tagName(id) }}<button class="x" @click="removeTag(id, editTagIds)">✕</button>
          </span>
          <input v-model="editTagInput" class="tag-input" placeholder="输入标签，回车或逗号添加"
                 @keydown="onEditTagKeydown" @blur="commitEditTag" />
        </div>
        <div v-if="availableEditTags.length" class="tag-suggest">
          <span class="sug-label">已有标签：</span>
          <button v-for="t in availableEditTags" :key="t.id" class="sug-chip" @click="selectTag(t.id, editTagIds)">＋ {{ t.name }}</button>
        </div>
      </div>
        </div>
        <div class="modal-foot">
          <button class="btn btn-ghost" @click="showEdit = false">取消</button>
          <button class="btn btn-primary" @click="saveEdit">保存</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.file-ico { width: 38px; height: 38px; border-radius: 10px; flex: none; display: inline-flex; align-items: center; justify-content: center; background: var(--primary-soft); color: var(--primary); font-size: 10px; font-weight: 700; }
.doc-tags { display: flex; gap: 5px; flex-wrap: wrap; margin-top: 5px; }
.tag-chip { padding: 5px 13px; border-radius: 999px; border: 1px solid var(--border-strong); background: #fff; color: var(--sub); font-size: 13px; cursor: pointer; font-family: inherit; transition: all var(--dur) var(--ease); }
.tag-chip.sm { padding: 2px 9px; font-size: 12px; cursor: default; color: var(--sub); }
.tag-chip.selected { display: inline-flex; align-items: center; gap: 5px; padding: 3px 10px; font-size: 12px; background: var(--primary-soft); color: var(--primary); border-color: transparent; cursor: default; }
.tag-chip.selected .x { border: none; background: none; color: var(--primary); cursor: pointer; font-size: 11px; padding: 0 1px; line-height: 1; }
.tag-input-wrap { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; padding: 9px 11px; border: 1px solid var(--border-strong); border-radius: var(--radius-sm); background: #fff; transition: all var(--dur) var(--ease); min-height: 44px; }
.tag-input-wrap:focus-within { border-color: var(--primary); box-shadow: 0 0 0 4px var(--primary-soft); }
.tag-input { flex: 1; min-width: 140px; border: none; outline: none; font-size: 13.5px; font-family: inherit; background: transparent; color: var(--text); padding: 4px 2px; }
.tag-suggest { margin-top: 9px; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.sug-label { font-size: 12px; color: var(--muted); }
.sug-chip { padding: 3px 11px; border-radius: 999px; background: #f8fafd; border: 1px dashed var(--border-strong); color: var(--sub); font-size: 12px; cursor: pointer; transition: all var(--dur) var(--ease); font-family: inherit; }
.sug-chip:hover { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }

/* 操作按钮悬停/键盘聚焦提示 */
.ops .btn { position: relative; }
.ops .btn::after {
  content: attr(data-tip);
  position: absolute;
  bottom: calc(100% + 7px);
  left: 50%;
  transform: translateX(-50%) translateY(3px);
  background: rgba(30, 41, 59, 0.94);
  color: #fff;
  font-size: 12px;
  line-height: 1.45;
  padding: 6px 10px;
  border-radius: 7px;
  max-width: 220px;
  white-space: normal;
  text-align: center;
  pointer-events: none;
  opacity: 0;
  transition: opacity 0.15s ease, transform 0.15s ease;
  z-index: 60;
  box-shadow: 0 6px 16px -4px rgba(0, 0, 0, 0.25);
}
.ops .btn:hover::after,
.ops .btn:focus-visible::after {
  opacity: 1;
  transform: translateX(-50%) translateY(0);
}
</style>
