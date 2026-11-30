<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import api from '@/api'
import { useUiStore } from '@/stores/ui'
import AppIcon from '@/components/AppIcon.vue'

const ui = useUiStore()
const cards = ref<any[]>([])
const q = ref('')
const statusFilter = ref('')
const tagFilter = ref('')
const allTags = ref<{ name: string; count: number }[]>([])

const showForm = ref(false)
const form = ref<any>({})
const editingId = ref<number | null>(null)
const saving = ref(false)
const tagInput = ref('')

const statusLabel: Record<string, string> = { draft: '草稿', published: '已发布', archived: '已归档', trashed: '回收站' }
const statusClass: Record<string, string> = { draft: 'badge-gray', published: 'badge-green', archived: 'badge-amber', trashed: 'badge-red' }

function fmtDate(t: string) {
  const d = new Date(t)
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`
}

async function load() {
  try {
    const { data } = await api.get('/pitfalls', { params: { q: q.value, status: statusFilter.value, tag: tagFilter.value } })
    cards.value = data
  } catch (e: any) { ui.toast(e.message, 'error') }
}

async function loadTags() {
  try { allTags.value = (await api.get('/pitfalls/tags')).data } catch { /* ignore */ }
}

onMounted(() => { load(); loadTags() })

function openCreate() {
  editingId.value = null
  form.value = { title: '', content: '', tags: [], is_pinned: false }
  tagInput.value = ''
  showForm.value = true
}
function openEdit(p: any) {
  editingId.value = p.id
  form.value = { title: p.title, content: p.content, tags: [...p.tags], is_pinned: p.is_pinned }
  tagInput.value = ''
  showForm.value = true
}

function addTag(name: string) {
  const t = name.trim()
  if (!t) return
  if (form.value.tags.includes(t)) return
  if (form.value.tags.length >= 10) { ui.toast('最多 10 个标签', 'error'); return }
  form.value.tags.push(t)
}
function removeTag(i: number) { form.value.tags.splice(i, 1) }
function commitTagInput() {
  const raw = tagInput.value.trim()
  tagInput.value = ''
  if (!raw) return
  raw.split(/[,，、\s]+/).filter(Boolean).forEach(addTag)
}
function onTagKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' || e.key === ',' || e.key === '，' || e.key === '、') {
    e.preventDefault()
    commitTagInput()
  }
}
const availableTags = computed(() =>
  allTags.value.filter(t => !form.value.tags.includes(t.name)).map(t => t.name))

async function save() {
  if (!form.value.content?.trim()) { ui.toast('内容不能为空', 'error'); return }
  saving.value = true
  try {
    if (editingId.value) await api.patch(`/pitfalls/${editingId.value}`, form.value)
    else await api.post('/pitfalls', form.value)
    ui.toast('已保存（草稿状态，发布后公开）')
    showForm.value = false
    await load(); await loadTags()
  } catch (e: any) { ui.toast(e.message, 'error') } finally { saving.value = false }
}

async function act(p: any, action: string) {
  const map: Record<string, string> = { publish: '发布', withdraw: '撤回', trash: '删除' }
  if (action === 'trash' && !confirm(`确认删除卡片「${p.title || p.content.slice(0, 20)}」？将进入回收站。`)) return
  try {
    const method = action === 'trash' ? 'delete' : 'post'
    const url = action === 'trash' ? `/pitfalls/${p.id}` : `/pitfalls/${p.id}/${action}`
    await api[method](url)
    ui.toast(`${map[action]}成功`)
    await load(); await loadTags()
  } catch (e: any) { ui.toast(e.message, 'error') }
}
</script>

<template>
  <div class="page-anim">
    <div class="page-head">
      <div>
        <h2>避坑指南</h2>
        <div class="desc">以卡片记录经验，按标签分类，供用户端浏览</div>
      </div>
      <div class="toolbar"><button class="btn btn-primary" @click="openCreate"><AppIcon name="plus" :size="16" /> 创建卡片</button></div>
    </div>

    <div class="filters">
      <input v-model="q" class="input" style="max-width:220px" placeholder="搜索内容…" @input="load" />
      <select v-model="statusFilter" class="select" style="max-width:130px" @change="load">
        <option value="">全部状态</option>
        <option value="draft">草稿</option>
        <option value="published">已发布</option>
      </select>
      <button v-if="tagFilter" class="btn btn-ghost btn-sm" @click="tagFilter = ''; load()">清除标签筛选</button>
    </div>

    <div v-if="allTags.length" class="tag-tabs">
      <button class="tag-tab" :class="{ active: !tagFilter }" @click="tagFilter = ''; load()">全部</button>
      <button v-for="t in allTags" :key="t.name" class="tag-tab" :class="{ active: tagFilter === t.name }"
              @click="tagFilter = tagFilter === t.name ? '' : t.name; load()">
        {{ t.name }}<span class="cnt">{{ t.count }}</span>
      </button>
    </div>

    <div class="card-grid">
      <div v-for="p in cards" :key="p.id" class="pit-card" :class="{ pinned: p.is_pinned }">
        <div class="pc-head">
          <div class="pc-meta">
            <span class="badge" :class="statusClass[p.status]">{{ statusLabel[p.status] }}</span>
            <span v-if="p.is_pinned" class="badge badge-blue"><AppIcon name="pin" :size="12" /> 置顶</span>
          </div>
          <div class="pc-date"><AppIcon name="calendar" :size="13" /> {{ fmtDate(p.created_at) }}</div>
        </div>

        <div v-if="p.title" class="pc-title">{{ p.title }}</div>
        <div class="pc-content">{{ p.content }}</div>

        <div class="pc-foot">
          <div class="pc-tags">
            <span v-for="t in p.tags" :key="t" class="tag-chip">{{ t }}</span>
            <span v-if="!p.tags.length" class="tag-chip empty">未分类</span>
          </div>
          <div class="pc-ops">
            <button class="mini-btn" title="编辑" @click="openEdit(p)"><AppIcon name="edit" :size="14" /></button>
            <button v-if="p.status !== 'published'" class="mini-btn primary" title="发布" @click="act(p, 'publish')"><AppIcon name="check" :size="14" /></button>
            <button v-else class="mini-btn" title="撤回" @click="act(p, 'withdraw')"><AppIcon name="refresh" :size="14" /></button>
            <button class="mini-btn danger" title="删除" @click="act(p, 'trash')"><AppIcon name="trash" :size="14" /></button>
          </div>
        </div>
      </div>

      <div v-if="!cards.length" class="empty" style="grid-column:1/-1">
        <div class="big"><AppIcon name="warn" :size="40" /></div>
        <div>暂无避坑卡片，点击右上角「创建卡片」开始记录</div>
      </div>
    </div>

    <!-- 创建 / 编辑卡片 -->
    <div v-if="showForm" class="modal-mask" @click.self="showForm = false">
      <div class="modal" style="width:600px">
        <div class="modal-head"><b>{{ editingId ? '编辑卡片' : '创建卡片' }}</b><button class="icon-btn" @click="showForm = false">✕</button></div>
        <div class="modal-body">
          <div class="field">
            <label>标题（可选）</label>
            <input v-model="form.title" class="input" maxlength="200" placeholder="一句话概括这条避坑经验" />
          </div>
          <div class="field">
            <label>内容（必填）</label>
            <textarea v-model="form.content" class="textarea" style="min-height:130px" placeholder="记录踩坑的经过、后果与规避方法…"></textarea>
          </div>
          <div class="field">
            <label>标签</label>
            <div class="tag-input-wrap">
              <span v-for="(t, i) in form.tags" :key="t" class="tag-chip selected">
                {{ t }}<button class="x" @click="removeTag(i)">✕</button>
              </span>
              <input v-model="tagInput" class="tag-input" placeholder="输入标签，回车或逗号添加"
                     @keydown="onTagKeydown" @blur="commitTagInput" />
            </div>
            <div v-if="availableTags.length" class="tag-suggest">
              <span class="sug-label">已有标签：</span>
              <button v-for="t in availableTags" :key="t" class="sug-chip" @click="addTag(t)">＋ {{ t }}</button>
            </div>
          </div>
          <label style="display:flex;align-items:center;gap:8px;font-size:14px;cursor:pointer">
            <input v-model="form.is_pinned" type="checkbox" /> 置顶显示
          </label>
        </div>
        <div class="modal-foot">
          <button class="btn btn-ghost" @click="showForm = false">取消</button>
          <button class="btn btn-primary" :disabled="saving" @click="save">{{ saving ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.filters { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 14px; align-items: center; }
.tag-tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 18px; }
.tag-tab {
  display: inline-flex; align-items: center; gap: 7px; padding: 7px 15px; border-radius: 999px;
  background: #fff; border: 1px solid var(--border-strong); color: var(--sub); font-size: 13px;
  cursor: pointer; transition: all var(--dur) var(--ease); font-family: inherit;
}
.tag-tab:hover { border-color: var(--primary); color: var(--primary); }
.tag-tab.active { background: linear-gradient(135deg, #4f8df7, #3b82f6); border-color: transparent; color: #fff; box-shadow: var(--shadow-primary); }
.tag-tab .cnt { font-size: 11px; opacity: .75; background: rgba(0,0,0,.08); border-radius: 999px; padding: 0 7px; }
.tag-tab.active .cnt { background: rgba(255,255,255,.25); }

.card-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }
.pit-card {
  background: var(--card); border: 1px solid var(--border); border-radius: var(--radius);
  box-shadow: var(--shadow-sm); padding: 18px 18px 14px; display: flex; flex-direction: column; gap: 12px;
  transition: box-shadow var(--dur) var(--ease), transform var(--dur) var(--ease);
  position: relative; overflow: hidden;
}
.pit-card:hover { box-shadow: var(--shadow-lg); transform: translateY(-3px); }
.pit-card.pinned::before {
  content: ""; position: absolute; top: 0; left: 0; right: 0; height: 3px;
  background: linear-gradient(90deg, #60a5fa, #3b82f6);
}
.pc-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.pc-meta { display: flex; gap: 6px; flex-wrap: wrap; }
.pc-date { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--muted); flex: none; }
.pc-title { font-size: 15.5px; font-weight: 600; line-height: 1.4; }
.pc-content {
  color: var(--text-2); font-size: 13.5px; line-height: 1.75; white-space: pre-wrap;
  display: -webkit-box; -webkit-line-clamp: 5; -webkit-box-orient: vertical; overflow: hidden;
  flex: 1;
}
.pc-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; border-top: 1px solid var(--border); padding-top: 12px; }
.pc-tags { display: flex; gap: 6px; flex-wrap: wrap; flex: 1; min-width: 0; }
.tag-chip {
  display: inline-flex; align-items: center; gap: 5px; padding: 3px 10px; border-radius: 999px;
  background: var(--primary-soft); color: var(--primary); font-size: 12px; font-weight: 500; line-height: 1.5;
}
.tag-chip.empty { background: #f1f5f9; color: var(--sub); }
.pc-ops { display: flex; gap: 5px; flex: none; }
.mini-btn {
  width: 28px; height: 28px; border-radius: 8px; border: 1px solid var(--border);
  background: #fff; color: var(--sub); cursor: pointer; display: inline-flex; align-items: center; justify-content: center;
  transition: all var(--dur) var(--ease);
}
.mini-btn:hover { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
.mini-btn.primary:hover { border-color: var(--ok); color: var(--ok); background: var(--ok-soft); }
.mini-btn.danger:hover { border-color: var(--danger); color: var(--danger); background: var(--danger-soft); }

.tag-input-wrap {
  display: flex; flex-wrap: wrap; gap: 6px; align-items: center; padding: 9px 11px;
  border: 1px solid var(--border-strong); border-radius: var(--radius-sm); background: #fff;
  transition: all var(--dur) var(--ease); min-height: 44px;
}
.tag-input-wrap:focus-within { border-color: var(--primary); box-shadow: 0 0 0 4px var(--primary-soft); }
.tag-chip.selected .x { border: none; background: none; color: var(--primary); cursor: pointer; font-size: 11px; padding: 0 1px; line-height: 1; }
.tag-input { flex: 1; min-width: 140px; border: none; outline: none; font-size: 13.5px; font-family: inherit; background: transparent; color: var(--text); padding: 4px 2px; }
.tag-suggest { margin-top: 9px; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.sug-label { font-size: 12px; color: var(--muted); }
.sug-chip {
  padding: 3px 11px; border-radius: 999px; background: #f8fafd; border: 1px dashed var(--border-strong);
  color: var(--sub); font-size: 12px; cursor: pointer; transition: all var(--dur) var(--ease); font-family: inherit;
}
.sug-chip:hover { border-color: var(--primary); color: var(--primary); background: var(--primary-soft); }
</style>
