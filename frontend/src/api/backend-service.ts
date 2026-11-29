import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  Eligibility,
  EntryRow,
  OverviewResult,
  PageResult,
  ReleaseTodo,
  TodoReview,
} from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
  context: Record<string, string> = {},
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action, context }),
  })
  return await response.json()
}

/** 救护记录：读取全部放归待办（每个档案至多一条）。 */
export async function listReleaseTodos(): Promise<{ items: ReleaseTodo[]; total: number }> {
  const response = await request('/api/rescue_record/release-todos')
  if (!response.ok) throw new Error('放归待办读取失败')
  return await response.json()
}

/** 救护记录：值守人员打开待办时回查能否接续、是否已有回访资格。 */
export async function reviewReleaseTodo(todoNo: string): Promise<TodoReview> {
  const response = await request(`/api/rescue_record/release-todos/${todoNo}/review`)
  if (!response.ok) throw new Error('待办回查失败')
  return await response.json()
}

/** 救护记录：接续待办完成放归，生效前服务端会再次回查康复与个体。 */
export async function processReleaseTodo(
  todoNo: string,
  context: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/rescue_record/release-todos/${todoNo}/process`, {
    method: 'POST',
    body: JSON.stringify(context),
  })
  return await response.json()
}

/** 行为观测工作台：登记放归后跟踪前核对救护个体的成功放归回执。 */
export async function checkFollowUpEligibility(subject: string): Promise<Eligibility> {
  const response = await request('/api/rescue_record/follow-up-eligibility', {
    method: 'POST',
    body: JSON.stringify({ subject }),
  })
  if (!response.ok) throw new Error('回访资格核对失败')
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}
