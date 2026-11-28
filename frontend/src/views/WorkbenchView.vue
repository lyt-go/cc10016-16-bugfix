<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <template v-for="column in meta.fields" :key="column">
            <td v-if="column === '参与个体数'">
              <span v-if="isMissingCount(row)" class="badge badge-missing" data-testid="count-missing">
                缺数（未计数）
              </span>
              <span v-else-if="Number(row[column]) === 0" class="badge badge-zero" data-testid="count-zero">
                0（实际记录）
              </span>
              <span v-else>
                {{ row[column] ?? '—' }}
                <span class="badge badge-counted">已计数</span>
              </span>
            </td>
            <td v-else>{{ row[column] ?? '—' }}</td>
          </template>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="meta.key === 'behavior_observe'"
              class="link"
              type="button"
              :data-testid="`supplement-${row.id}`"
              @click="openSupplement(row)"
            >
              补报个体数
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}<template v-if="field === '参与个体数'">（留空＝未计数/缺数，填 0＝实际记录 0）</template></span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="isRequired(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="supplementTarget" class="modal-backdrop" data-testid="supplement-modal">
      <form class="modal" @submit.prevent="submitSupplement">
        <h3>补报参与个体数（观测 #{{ supplementTarget.id }}）</h3>
        <p class="page-desc">
          原始记载：{{ supplementTarget['原始记载'] || '（空）' }} ｜
          当前计数状态：{{ isMissingCount(supplementTarget) ? '缺数' : '已计数' }}
        </p>
        <label class="create-field">
          <span>补报个体数（留空仍为缺数；填 0 表示实际记录 0）</span>
          <input v-model="supplementValue" data-testid="supplement-input" type="number" />
        </label>
        <p v-if="supplementReceipt" class="page-desc" data-testid="supplement-receipt">
          回执号：{{ supplementReceipt.receipt_no }} ｜
          {{ supplementReceipt.duplicate ? '重复补报，沿用原回执，不重复计数' : '已受理，计数资格仅计一次' }}
        </p>
        <div class="page-actions">
          <button class="btn" type="button" @click="supplementTarget = null">关闭</button>
          <button class="btn primary" data-testid="supplement-submit" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '提交补报' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  listEntries,
  moduleMeta,
  runAction as applyAction,
  submitCountSupplement,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const supplementTarget = ref<EntryRow | null>(null)
const supplementValue = ref('')
const supplementReceipt = ref<{ receipt_no: string; duplicate: boolean } | null>(null)

// 参与个体数允许留空：空是「缺数（未计数）」，和实际 0 是两种身份。
const OPTIONAL_FIELDS = new Set(['参与个体数'])
function isRequired(field: string): boolean {
  return !OPTIONAL_FIELDS.has(field)
}

function isMissingCount(row: EntryRow): boolean {
  if (row['计数状态'] === '缺数') return true
  const value = row['参与个体数']
  return value === null || value === undefined || value === ''
}
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === meta.statuses[meta.statuses.length - 1]).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

function openSupplement(row: EntryRow) {
  supplementTarget.value = row
  supplementValue.value = isMissingCount(row) ? '' : String(row['参与个体数'] ?? '')
  supplementReceipt.value = null
  errorMessage.value = ''
}

async function submitSupplement() {
  if (!supplementTarget.value) return
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await submitCountSupplement(Number(supplementTarget.value.id), supplementValue.value.trim())
    supplementReceipt.value = { receipt_no: result.receipt.receipt_no, duplicate: Boolean(result.duplicate) }
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '补报失败'
  } finally {
    creating.value = false
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
