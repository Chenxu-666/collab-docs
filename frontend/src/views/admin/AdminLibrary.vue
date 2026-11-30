<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import api from '@/api'
import { useUiStore } from '@/stores/ui'
import AppIcon from '@/components/AppIcon.vue'

const ui = useUiStore()
const albums = ref<any[]>([])
const images = ref<any[]>([])
const tags = ref<any[]>([])
const activeAlbum = ref(0)
const activeTag = ref(0)
const thumbs = ref<Record<number, string>>({})
const statusFilter = ref('')

const showUpload = ref(false)
const upFiles = ref<File[]>([])
const upAlbum = ref<number | null>(null)
const upTagIds = ref<number[]>([])
const newTagName = ref('')
const uploading = ref(false)
const imgInput = ref<HTMLInputElement | null>(null)

const showAlbum = ref(false)
const newAlbumName = ref('')

const editTarget = ref<any>(null)
const showEdit = ref(false)
const editTitle = ref('')
const editDesc = ref('')
const editTagIds = ref<number[]>([])

const lb = ref(false)
const lbIndex = ref(0)
const lbUrl = ref('')

const filtered = computed(() => images.value.filter((i) => {
  if (activeAlbum.value !== 0 && i.album_id !== activeAlbum.value) return false
  if (activeTag.value !== 0 && !(i.tag_ids || []).includes(activeTag.value)) return false
  return true
}))

async function load() {
  try {
    const [a, im, t] = await Promise.all([
      api.get('/albums'),
      api.get('/images', { params: { status: statusFilter.value } }),
      api.get('/tags')
    ])
    albums.value = a.data
    images.value = im.data
    tags.value = t.data
    images.value.forEach((img: any) => loadThumb(img))
  } catch (e: any) { ui.toast(e.message, 'error') }
}
async function loadThumb(img: any) {
  try {
    const res = await api.get(`/images/${img.id}/thumb`, { responseType: 'blob' })
    thumbs.value[img.id] = URL.createObjectURL(res.data)
  } catch { /* ignore */ }
}

function toggleTag(id: number, target: number[]) {
  const i = target.indexOf(id)
  if (i >= 0) target.splice(i, 1)
  else target.push(id)
}

async function createTagThenSelect() {
  const name = newTagName.value.trim()
  if (!name) { ui.toast('请输入标签名称', 'error'); return }
  try {
    const { data } = await api.post('/tags', { name })
    tags.value.push(data)
    upTagIds.value.push(data.id)
    newTagName.value = ''
    ui.toast(`已新建标签「${name}」`)
  } catch (e: any) { ui.toast(e.message, 'error') }
}

function onPickFiles(e: Event) {
  const t = e.target as HTMLInputElement
  upFiles.value = Array.from(t.files || [])
}
async function doUpload() {
  if (!upFiles.value.length) { ui.toast('请先选择图片', 'error'); return }
  const fd = new FormData()
  upFiles.value.forEach((f) => fd.append('files', f))
  if (upAlbum.value) fd.append('album_id', String(upAlbum.value))
  if (upTagIds.value.length) fd.append('tag_ids', upTagIds.value.join(','))
  uploading.value = true
  try {
    const { data } = await api.post('/images', fd, { timeout: 0 })
    if (data.failed && data.failed.length) {
      const msgs = data.failed.map((f: any) => `${f.name}：${f.reason}`).join('；')
      ui.toast(`部分图片上传失败（${msgs}）`, 'error')
    } else if (data.created && data.created.length) {
      ui.toast(`已上传 ${data.created.length} 张图片（草稿状态）`)
    } else {
      ui.toast('没有图片被成功上传', 'error')
    }
    showUpload.value = false; upFiles.value = []; upTagIds.value = []
    await load()
  } catch (e: any) { ui.toast(e.message, 'error') } finally { uploading.value = false }
}

async function createAlbum() {
  if (!newAlbumName.value.trim()) { ui.toast('请输入相册名称', 'error'); return }
  try {
    await api.post('/albums', { name: newAlbumName.value.trim() })
    ui.toast('相册创建成功')
    showAlbum.value = false; newAlbumName.value = ''
    await load()
  } catch (e: any) { ui.toast(e.message, 'error') }
}

function openEdit(img: any) {
  editTarget.value = img
  editTitle.value = img.title
  editDesc.value = img.description || ''
  editTagIds.value = [...(img.tag_ids || [])]
  showEdit.value = true
}
async function saveEdit() {
  try {
    await api.patch(`/images/${editTarget.value.id}`, { title: editTitle.value, description: editDesc.value, tag_ids: editTagIds.value })
    ui.toast('已保存')
    showEdit.value = false
    await load()
  } catch (e: any) { ui.toast(e.message, 'error') }
}

async function act(img: any, action: string) {
  if (action === 'trash' && !confirm(`确认删除图片「${img.title}」？将进入回收站。`)) return
  try {
    const method = action === 'trash' ? 'delete' : 'post'
    const url = action === 'trash' ? `/images/${img.id}` : `/images/${img.id}/${action}`
    await api[method](url)
    ui.toast(action === 'publish' ? '已发布' : action === 'withdraw' ? '已撤回' : '已删除')
    await load()
  } catch (e: any) { ui.toast(e.message, 'error') }
}

async function openLb(i: number) {
  lbIndex.value = i; lb.value = true; lbUrl.value = ''
  const img = filtered.value[i]
  try { lbUrl.value = URL.createObjectURL((await api.get(`/images/${img.id}/file`, { responseType: 'blob' })).data) } catch { /* ignore */ }
}
function stepLb(d: number) {
  const n = (lbIndex.value + d + filtered.value.length) % filtered.value.length
  openLb(n)
}

function onKey(e: KeyboardEvent) { if (e.key === 'Escape') lb.value = false }

watch(lb, (v) => {
  if (v) { document.body.style.overflow = 'hidden'; window.addEventListener('keydown', onKey) }
  else { document.body.style.overflow = ''; window.removeEventListener('keydown', onKey) }
})

onBeforeUnmount(() => {
  document.body.style.overflow = ''
  window.removeEventListener('keydown', onKey)
})

const statusLabel: Record<string, string> = { draft: '草稿', published: '已发布', archived: '已归档', trashed: '回收站' }

onMounted(load)
</script>

<template>
  <div class="page-anim">
    <div class="page-head">
      <div>
        <h2>图片库管理</h2>
        <div class="desc">相册 / 批量上传 / 自定义标签 / 发布 / 撤回 / 删除</div>
      </div>
      <div class="toolbar">
        <button class="btn btn-ghost" @click="showAlbum = true">＋ 新建相册</button>
        <button class="btn btn-primary" @click="showUpload = true">＋ 上传图片</button>
      </div>
    </div>

    <div class="toolbar" style="margin-bottom:16px;flex-wrap:wrap;gap:10px">
      <div class="album-tabs" style="margin:0">
        <button class="album-tab" :class="{ active: activeAlbum === 0 }" @click="activeAlbum = 0">全部相册</button>
        <button v-for="a in albums" :key="a.id" class="album-tab" :class="{ active: activeAlbum === a.id }" @click="activeAlbum = a.id">{{ a.name }}</button>
      </div>
      <div class="tag-filter" style="margin-left:auto;display:flex;align-items:center;gap:8px;flex-wrap:wrap">
        <button class="tag-chip" :class="{ on: activeTag === 0 }" @click="activeTag = 0">全部标签</button>
        <button v-for="t in tags" :key="t.id" class="tag-chip" :class="{ on: activeTag === t.id }" @click="activeTag = t.id">{{ t.name }}</button>
      </div>
      <select v-model="statusFilter" class="select" style="max-width:130px" @change="load">
        <option value="">全部状态</option>
        <option value="draft">草稿</option>
        <option value="published">已发布</option>
      </select>
    </div>

    <div class="photo-grid">
      <div v-for="(img, i) in filtered" :key="img.id" class="ph-card">
        <div class="ph-thumb" @click="openLb(i)">
          <img v-if="thumbs[img.id]" :src="thumbs[img.id]" :alt="img.title" />
          <div v-else style="color:var(--muted);font-size:13px">加载中…</div>
        </div>
        <div class="ph-info">
          <span class="t">{{ img.title }}</span>
          <span class="badge" :class="img.status === 'published' ? 'badge-green' : 'badge-gray'" style="flex:none">{{ statusLabel[img.status] }}</span>
        </div>
        <div v-if="img.tags?.length" class="ph-tags">
          <span v-for="t in img.tags" :key="t.id" class="tag-chip sm" :style="{ borderColor: t.color }">{{ t.name }}</span>
        </div>
        <div class="ph-ops">
          <button @click="openEdit(img)">编辑</button>
          <button v-if="img.status !== 'published'" @click="act(img, 'publish')">发布</button>
          <button v-else @click="act(img, 'withdraw')">撤回</button>
          <button class="del" @click="act(img, 'trash')">删除</button>
        </div>
      </div>
    </div>
    <div v-if="!filtered.length" class="empty"><div class="big"><AppIcon name="image" :size="40" /></div>暂无图片</div>

    <!-- 灯箱 -->
    <div v-if="lb" class="lightbox" @click.self="lb = false">
      <button class="lb-close" @click="lb = false">✕</button>
      <div class="lb-stage" @click.self="lb = false">
        <button class="lb-arrow lb-prev" @click="stepLb(-1)">‹</button>
        <img v-if="lbUrl" class="lb-img" :src="lbUrl" :alt="filtered[lbIndex]?.title" />
        <button class="lb-arrow lb-next" @click="stepLb(1)">›</button>
      </div>
      <div class="lb-cap"><b>{{ filtered[lbIndex]?.title }}</b><span>{{ lbIndex + 1 }} / {{ filtered.length }}</span></div>
    </div>

    <!-- 上传 -->
    <div v-if="showUpload" class="modal-mask" @click.self="showUpload = false">
      <div class="modal" style="width:560px">
        <div class="modal-head"><b>上传图片</b><button class="icon-btn" @click="showUpload = false">✕</button></div>
        <div class="modal-body">
          <div class="up-zone" @click="imgInput?.click()">
            <span class="big"><AppIcon name="image" :size="34" /></span>
            <div>{{ upFiles.length ? `已选择 ${upFiles.length} 张` : '点击选择（支持批量）' }}</div>
            <div class="fmt">png / jpg / jpeg，单张 ≤ 20MB</div>
          </div>
          <input ref="imgInput" type="file" accept=".png,.jpg,.jpeg,image/png,image/jpeg" multiple style="display:none" @change="onPickFiles" />
          <div class="field" style="margin-top:16px"><label>归属相册</label>
            <select v-model="upAlbum" class="select">
              <option :value="null">未分类</option>
              <option v-for="a in albums" :key="a.id" :value="a.id">{{ a.name }}</option>
            </select>
          </div>
          <div class="field"><label>选择标签（可多选）</label>
            <div class="tag-select">
              <button v-for="t in tags" :key="t.id" type="button" class="tag-chip"
                      :class="{ on: upTagIds.includes(t.id) }" @click="toggleTag(t.id, upTagIds)">{{ t.name }}</button>
              <span v-if="!tags.length" style="color:var(--muted);font-size:13px">暂无标签，可在下方新建</span>
            </div>
          </div>
          <div class="field"><label>新建标签</label>
            <div style="display:flex;gap:8px">
              <input v-model="newTagName" class="input" placeholder="如：现代简约" @keyup.enter="createTagThenSelect" />
              <button type="button" class="btn btn-ghost" @click="createTagThenSelect">新建并选中</button>
            </div>
          </div>
        </div>
        <div class="modal-foot">
          <button class="btn btn-ghost" @click="showUpload = false">取消</button>
          <button class="btn btn-primary" :disabled="!upFiles.length || uploading" @click="doUpload">{{ uploading ? '上传中…' : '确认上传' }}</button>
        </div>
      </div>
    </div>

    <!-- 新建相册 -->
    <div v-if="showAlbum" class="modal-mask" @click.self="showAlbum = false">
      <div class="modal" style="width:400px">
        <div class="modal-head"><b>新建相册</b><button class="icon-btn" @click="showAlbum = false">✕</button></div>
        <div class="modal-body"><div class="field"><label>相册名称</label><input v-model="newAlbumName" class="input" placeholder="如：客厅参考" /></div></div>
        <div class="modal-foot"><button class="btn btn-ghost" @click="showAlbum = false">取消</button><button class="btn btn-primary" @click="createAlbum">创建</button></div>
      </div>
    </div>

    <!-- 编辑图片 -->
    <div v-if="showEdit" class="modal-mask" @click.self="showEdit = false">
      <div class="modal" style="width:520px">
        <div class="modal-head"><b>编辑图片</b><button class="icon-btn" @click="showEdit = false">✕</button></div>
        <div class="modal-body">
          <div class="field"><label>标题</label><input v-model="editTitle" class="input" /></div>
          <div class="field"><label>描述</label><textarea v-model="editDesc" class="textarea" style="min-height:70px"></textarea></div>
          <div class="field"><label>标签</label>
            <div class="tag-select">
              <button v-for="t in tags" :key="t.id" type="button" class="tag-chip"
                      :class="{ on: editTagIds.includes(t.id) }" @click="toggleTag(t.id, editTagIds)">{{ t.name }}</button>
              <span v-if="!tags.length" style="color:var(--muted);font-size:13px">暂无标签，可在上传时新建</span>
            </div>
          </div>
        </div>
        <div class="modal-foot"><button class="btn btn-ghost" @click="showEdit = false">取消</button><button class="btn btn-primary" @click="saveEdit">保存</button></div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tag-filter { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.tag-chip {
  padding: 5px 13px; border-radius: 999px; border: 1px solid var(--border-strong);
  background: #fff; color: var(--sub); font-size: 13px; cursor: pointer; font-family: inherit;
  transition: all var(--dur) var(--ease);
}
.tag-chip.on { background: var(--primary); border-color: var(--primary); color: #fff; }
.tag-chip.sm { padding: 2px 9px; font-size: 12px; cursor: default; color: var(--sub); }
.ph-tags { display: flex; gap: 5px; flex-wrap: wrap; padding: 0 10px 8px; }
.tag-select { display: flex; gap: 8px; flex-wrap: wrap; padding: 8px 0; }
</style>
