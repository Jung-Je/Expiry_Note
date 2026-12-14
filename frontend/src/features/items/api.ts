import { api } from '../../lib/api'

export type ItemCategory = 'subscription' | 'contract' | 'warranty' | 'membership' | 'insurance' | 'other'
export type ItemStatus = 'expired' | 'urgent' | 'upcoming' | 'normal'
export type BillingCycle = 'one_time' | 'monthly' | 'yearly'

export interface ExpiryItem {
  id: number
  title: string
  category: ItemCategory
  expiry_date: string
  amount: number | null
  memo: string
  notify_days_before: number
  billing_cycle: BillingCycle
  contract_end_date: string | null
  cancel_url: string
  is_cancelled: boolean
  days_until_expiry: number
  status: ItemStatus
  /** 이미 지난 반복(매월/매년) 결제 — "만료됨" 대신 "결제됨"으로 보인다(백엔드 ExpiryItem.is_paid). */
  is_paid: boolean
  created_at: string
  updated_at: string
}

export interface ExpiryItemPayload {
  title: string
  category: ItemCategory
  expiry_date: string
  amount: number | null
  memo: string
  notify_days_before: number
  billing_cycle: BillingCycle
  contract_end_date: string | null
  cancel_url: string
}

export interface ListItemsParams {
  category?: string
  status?: string
  search?: string
  date?: string
  // "YYYY-MM" — expiry_date가 그 달에 속하는 항목만.
  month?: string
}

export interface CategoryStat {
  category: ItemCategory
  label: string
  count: number
  total_amount: number
}

export interface StatusStat {
  status: ItemStatus
  label: string
  count: number
}

export interface MonthlyAmount {
  month: string
  total_amount: number
}

export interface ItemStats {
  total_count: number
  expiring_soon_count: number
  by_category: CategoryStat[]
  by_status: StatusStat[]
  monthly_amounts: MonthlyAmount[]
}

export async function listItems(params?: ListItemsParams): Promise<ExpiryItem[]> {
  const { data } = await api.get<ExpiryItem[]>('/items/', { params })
  return data
}

export async function getItem(id: number | string): Promise<ExpiryItem> {
  const { data } = await api.get<ExpiryItem>(`/items/${id}/`)
  return data
}

export async function createItem(payload: ExpiryItemPayload): Promise<ExpiryItem> {
  const { data } = await api.post<ExpiryItem>('/items/', payload)
  return data
}

export async function updateItem(
  id: number | string,
  payload: ExpiryItemPayload,
): Promise<ExpiryItem> {
  const { data } = await api.patch<ExpiryItem>(`/items/${id}/`, payload)
  return data
}

export async function deleteItem(id: number | string): Promise<void> {
  await api.delete(`/items/${id}/`)
}

export async function setItemCancelled(
  id: number | string,
  is_cancelled: boolean,
): Promise<ExpiryItem> {
  const { data } = await api.patch<ExpiryItem>(`/items/${id}/`, { is_cancelled })
  return data
}

export async function getItemStats(): Promise<ItemStats> {
  const { data } = await api.get<ItemStats>('/items/stats/')
  return data
}

export interface CalendarDay {
  date: string
  items: ExpiryItem[]
}

export interface MonthlyCalendar {
  year: number
  month: number
  days: CalendarDay[]
}

export async function getMonthlyCalendar(params: {
  year: number
  month: number
}): Promise<MonthlyCalendar> {
  const { data } = await api.get<MonthlyCalendar>('/items/calendar/', { params })
  return data
}

export interface CalendarNote {
  date: string
  content: string
  updated_at: string
}

export async function listCalendarNotes(params: {
  year: number
  month: number
}): Promise<CalendarNote[]> {
  const { data } = await api.get<CalendarNote[]>('/items/calendar/notes/', { params })
  return data
}

export async function upsertCalendarNote(date: string, content: string): Promise<CalendarNote> {
  const { data } = await api.put<CalendarNote>(`/items/calendar/notes/${date}/`, { content })
  return data
}

export async function deleteCalendarNote(date: string): Promise<void> {
  await api.delete(`/items/calendar/notes/${date}/`)
}
