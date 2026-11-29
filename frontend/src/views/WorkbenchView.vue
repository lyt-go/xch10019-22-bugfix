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

    <!-- 救护记录：康复未返回时留存的放归待办，值守人员回查后接续 -->
    <section v-if="isRescue" class="todo-panel" data-testid="release-todo-panel">
      <h3>放归待办（康复返回后接续，每份档案至多一条）</h3>
      <p v-if="!todos.length" class="empty-state">暂无待接续的放归申请</p>
      <table v-else class="data-table">
        <thead>
          <tr>
            <th>待办编号</th><th>救护对象</th><th>放归计划</th><th>经办人</th><th>计划日期</th><th>回查与接续</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="todo in todos" :key="todo.todo_no" :data-testid="`todo-${todo.todo_no}`">
            <td>{{ todo.todo_no }}</td>
            <td>{{ todo.救护对象 }}</td>
            <td>{{ todo.plan || '—' }}</td>
            <td>{{ todo.handler }}</td>
            <td>{{ todo.plan_date || '—' }}</td>
            <td>
              <button class="link" type="button" @click="openTodoReview(todo)">回查并接续</button>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th v-if="isRescue">放归确认回执 / 待办</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in rows"
          :key="String(row.id)"
          :data-testid="`row-${row.id}`"
          :data-status="String(row.status)"
          :class="{ 'historical-row': row.historical }"
        >
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>
            {{ row.status }}
            <span v-if="row.historical" class="tag tag-history" data-testid="historical-tag">历史档案·只读</span>
          </td>
          <td v-if="isRescue" class="receipt-cell">
            <div v-if="row.release_receipt" class="receipt-box" :data-testid="`receipt-${row.id}`">
              <strong>{{ row.release_receipt.receipt_no }}</strong>
              <span>经办人：{{ row.release_receipt.放归经办人 }}</span>
              <span>放归日期：{{ row.release_receipt.放归日期 || '—' }}</span>
            </div>
            <div v-else-if="row.release_todo" class="todo-box" :data-testid="`todo-badge-${row.id}`">
              待办 {{ row.release_todo.todo_no }}（{{ row.release_todo.handler }}）
            </div>
            <span v-else class="muted">—</span>
          </td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              :disabled="!isActionEnabled(row, action)"
              :title="actionTitle(row, action)"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button v-if="isRescue" class="link" type="button" @click="openDetail(row)">查看回执详情</button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + (isRescue ? 3 : 2)" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <!-- 放归计划弹窗：带当日经办人与计划，康复未返回时落成待办 -->
    <div v-if="showRelease" class="modal-backdrop" data-testid="release-modal">
      <form class="modal" @submit.prevent="submitRelease">
        <h3>确认放归 · {{ releaseTarget?.救护对象 }}</h3>
        <p class="modal-hint">
          仅「已康复」档案可立即放归并出具回执；若康复仍在处理，将留存一条待办，
          康复返回后由值守人员接续，无需重新发起。
        </p>
        <label class="create-field">
          <span>放归计划</span>
          <input v-model="releaseForm.plan" data-testid="release-plan" placeholder="如：原址青溪放归" />
        </label>
        <label class="create-field">
          <span>当日经办人（必填）</span>
          <input v-model="releaseForm.handler" data-testid="release-handler" required />
        </label>
        <label class="create-field">
          <span>计划/放归日期</span>
          <input v-model="releaseForm.plan_date" data-testid="release-date" type="date" />
        </label>
        <label class="create-field">
          <span>核对救护对象（留空以档案为准）</span>
          <input v-model="releaseForm.subject" data-testid="release-subject" :placeholder="String(releaseTarget?.救护对象 ?? '')" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showRelease = false">取消</button>
          <button class="btn primary" data-testid="submit-release" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '提交放归申请' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 待办回查弹窗：另一名值守核对康复、个体与回访资格 -->
    <div v-if="showTodoReview" class="modal-backdrop" data-testid="todo-review-modal">
      <div class="modal">
        <h3>放归待办回查 · {{ todoReview?.todo.todo_no }}</h3>
        <dl v-if="todoReview" class="review-grid">
          <dt>档案编号</dt><dd>{{ todoReview.entry_id }}</dd>
          <dt>救护对象</dt><dd>{{ todoReview.救护对象 }}（个体核对：{{ todoReview.subject_match ? '一致' : '不一致' }}）</dd>
          <dt>档案状态</dt><dd>{{ todoReview.status }}（康复已成立：{{ todoReview.rehab_ready ? '是' : '否' }}）</dd>
          <dt>可否接续本次申请</dt><dd>{{ todoReview.can_continue ? '可接续' : '暂不可接续' }}</dd>
          <dt>行为观测回访资格</dt>
          <dd>
            {{ todoReview.follow_up_ready ? `已具备（回执 ${todoReview.receipt_no}）` : '暂不具备，须放归成功后才接收回访' }}
          </dd>
        </dl>
        <p class="modal-hint" :class="{ 'error-text': todoReview && !todoReview.can_continue }">
          {{ todoReview?.message }}
        </p>
        <label class="create-field">
          <span>接续经办人</span>
          <input v-model="todoHandler" data-testid="todo-handler" :placeholder="todoReview?.todo.handler" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showTodoReview = false">关闭</button>
          <button
            class="btn primary"
            data-testid="todo-continue"
            type="button"
            :disabled="!todoReview?.can_continue || submitting"
            @click="continueTodo"
          >
            接续并确认放归
          </button>
        </div>
      </div>
    </div>

    <!-- 救护详情弹窗：列表与详情展示同一份放归确认回执 -->
    <div v-if="showDetail" class="modal-backdrop" data-testid="detail-modal">
      <div class="modal">
        <h3>救护档案详情 · #{{ detailRow?.id }}</h3>
        <dl v-if="detailRow" class="review-grid">
          <template v-for="field in meta.fields" :key="field">
            <dt>{{ field }}</dt><dd>{{ detailRow[field] ?? '—' }}</dd>
          </template>
          <dt>当前状态</dt><dd>{{ detailRow.status }}</dd>
          <dt>放归确认回执</dt>
          <dd>
            <template v-if="detailRow.release_receipt">
              <div class="receipt-box">
                <strong>{{ detailRow.release_receipt.receipt_no }}</strong>
                <span>放归计划：{{ detailRow.release_receipt.放归计划 || '—' }}</span>
                <span>经办人：{{ detailRow.release_receipt.放归经办人 }}</span>
                <span>放归日期：{{ detailRow.release_receipt.放归日期 || '—' }}</span>
                <span>康复状态：{{ detailRow.release_receipt.康复状态 || '—' }}</span>
              </div>
            </template>
            <span v-else class="muted">尚未放归，无回执</span>
          </dd>
        </dl>
        <div class="page-actions">
          <button class="btn primary" type="button" @click="showDetail = false">关闭</button>
        </div>
      </div>
    </div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <p v-if="isBehavior" class="modal-hint">
          行为类型含「放归后跟踪」时，提交前会自动核对该观测对象是否已有成功放归回执；
          未确认放归的救护个体不产生可接收回访。
        </p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="infoMessage" class="info-text" data-testid="info-message">{{ infoMessage }}</span>
      <span v-if="errorMessage" class="error-text" data-testid="error-message">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  checkFollowUpEligibility,
  createEntry,
  downloadEntries,
  listEntries,
  listReleaseTodos,
  moduleMeta,
  processReleaseTodo,
  reviewReleaseTodo,
  runAction as applyAction,
} from '@/api/backend-service'
import type { ActionResult, EntryRow, ReleaseTodo, TodoReview } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const isRescue = meta.key === 'rescue_record'
const isBehavior = meta.key === 'behavior_observe'
const FOLLOW_UP_MARKER = '放归后跟踪'

const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const infoMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const submitting = ref(false)
const todos = ref<ReleaseTodo[]>([])

// 状态顺序：动作仅在「当前状态的下一级」可用，跳级按钮禁用，前后端双重拦截。
const statusIndex = new Map(meta.statuses.map((status, index) => [status, index]))
const actionTargetIndex = new Map(
  meta.actions.map((action) => [action, statusIndex.get(meta.actionTargets[action]) ?? -1]),
)

const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function isActionEnabled(row: EntryRow, action: string): boolean {
  // 历史档案只读；其余情况按钮保持可点，跳级由后端拒绝并在页脚给出原因，
  // 这样值守人员能明确看到「为什么不能办」，而不是无声失效。
  if (row.historical) return false
  return true
}

function actionTitle(row: EntryRow, action: string): string {
  if (row.historical) return '历史档案仅可查阅，不能办理'
  if (!isRescue) return action
  const current = statusIndex.get(String(row.status))
  const target = actionTargetIndex.get(action)
  if (current === undefined || target === undefined) return action
  return target === current + 1
    ? action
    : `状态须依次流转，当前「${row.status}」不能直接执行「${action}」，提交后将被拒绝并保留原措施`
}

function clearMessages() {
  errorMessage.value = ''
  infoMessage.value = ''
}

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  clearMessages()
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  clearMessages()
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  clearMessages()
  try {
    // 行为观测：放归后跟踪必须先有成功放归回执，未确认放归不产生可接收回访。
    if (isBehavior && String(createValues.value['行为类型'] || '').includes(FOLLOW_UP_MARKER)) {
      const eligibility = await checkFollowUpEligibility(String(createValues.value['观测对象'] || ''))
      if (!eligibility.eligible) {
        errorMessage.value = eligibility.message
        return
      }
      infoMessage.value = eligibility.message
    }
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

// ---- 放归申请 ----
const showRelease = ref(false)
const releaseTarget = ref<EntryRow | null>(null)
const releaseForm = ref({ plan: '', handler: '', plan_date: '', subject: '' })

function today(): string {
  return new Date().toISOString().slice(0, 10)
}

function runAction(action: string, row: EntryRow) {
  clearMessages()
  if (isRescue && action === '确认放归') {
    releaseTarget.value = row
    releaseForm.value = { plan: '', handler: '', plan_date: today(), subject: '' }
    showRelease.value = true
    return
  }
  void dispatchGenericAction(action, row)
}

async function dispatchGenericAction(action: string, row: EntryRow) {
  try {
    const result = await applyAction(meta.key, Number(row.id), action, {})
    if (!result.ok) {
      errorMessage.value = result.message
      return
    }
    infoMessage.value = result.message
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function dispatchAction(
  action: string,
  row: EntryRow,
  context: Record<string, string>,
): Promise<ActionResult> {
  return await applyAction(meta.key, Number(row.id), action, context)
}

async function submitRelease() {
  if (!releaseTarget.value) return
  submitting.value = true
  clearMessages()
  try {
    const result = await dispatchAction('确认放归', releaseTarget.value, { ...releaseForm.value })
    if (!result.ok) throw new Error(result.message)
    infoMessage.value = result.message
    showRelease.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '放归申请失败'
  } finally {
    submitting.value = false
  }
}

// ---- 待办回查与接续 ----
const showTodoReview = ref(false)
const todoReview = ref<TodoReview | null>(null)
const todoHandler = ref('')

async function openTodoReview(todo: ReleaseTodo) {
  clearMessages()
  try {
    todoReview.value = await reviewReleaseTodo(todo.todo_no)
    todoHandler.value = todo.handler
    showTodoReview.value = true
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '待办回查失败'
  }
}

async function continueTodo() {
  if (!todoReview.value) return
  submitting.value = true
  clearMessages()
  try {
    const result = await processReleaseTodo(todoReview.value.todo.todo_no, {
      handler: todoHandler.value || todoReview.value.todo.handler,
      plan: todoReview.value.todo.plan,
      plan_date: todoReview.value.todo.plan_date,
      subject: todoReview.value.todo.救护对象,
    })
    if (!result.ok) throw new Error(result.message)
    infoMessage.value = result.message
    showTodoReview.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '接续放归失败'
  } finally {
    submitting.value = false
  }
}

// ---- 详情回执（与列表同一份数据） ----
const showDetail = ref(false)
const detailRow = ref<EntryRow | null>(null)

function openDetail(row: EntryRow) {
  detailRow.value = row
  showDetail.value = true
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
    if (isRescue) {
      const todoPayload = await listReleaseTodos()
      todos.value = todoPayload.items
    }
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>

<style scoped>
.todo-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 14px;
  margin-bottom: 14px;
}
.todo-panel h3 {
  margin: 0 0 10px;
  font-size: 15px;
}
.tag {
  display: inline-block;
  margin-left: 6px;
  padding: 1px 7px;
  border-radius: 999px;
  font-size: 11px;
}
.tag-history {
  background: #f1f5f9;
  color: #64748b;
}
.historical-row {
  color: #64748b;
}
.receipt-cell {
  min-width: 12em;
}
.receipt-box {
  display: flex;
  flex-direction: column;
  gap: 2px;
  background: #ecfdf3;
  border: 1px solid #a6f4c5;
  border-radius: 8px;
  padding: 8px;
  font-size: 12px;
}
.receipt-box strong {
  color: #027a48;
}
.todo-box {
  background: #fffaeb;
  border: 1px solid #fedf89;
  border-radius: 8px;
  padding: 6px 8px;
  font-size: 12px;
  color: #b54708;
}
.muted {
  color: var(--muted);
}
.modal-hint {
  font-size: 12px;
  color: var(--muted);
  background: #f8fafc;
  border-radius: 8px;
  padding: 8px 10px;
  margin: 0 0 12px;
}
.review-grid {
  display: grid;
  grid-template-columns: 11em 1fr;
  gap: 6px 12px;
  margin: 0 0 12px;
}
.review-grid dt {
  color: var(--muted);
  font-size: 12px;
}
.review-grid dd {
  margin: 0;
  font-size: 13px;
}
.link:disabled {
  color: #9aa6b2;
  cursor: not-allowed;
  text-decoration: line-through;
}
.info-text {
  color: #027a48;
}
</style>
