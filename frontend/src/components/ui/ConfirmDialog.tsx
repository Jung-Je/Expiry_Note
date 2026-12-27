import type { ReactNode } from 'react'
import { AlertIcon } from '../icons'
import { Modal } from './Modal'

interface ConfirmDialogProps {
  title: string
  description: string
  confirmLabel: string
  cancelLabel?: string
  onConfirm: () => void
  onCancel: () => void
  isConfirming?: boolean
  // 설명 아래에 넣을 입력란 등(예: 탈퇴 전 비밀번호 확인).
  children?: ReactNode
}

/** 파괴적/되돌리기 어려운 동작(로그아웃, 탈퇴 등) 전에 확인받는 모달. */
export function ConfirmDialog({
  title,
  description,
  confirmLabel,
  cancelLabel = '취소',
  onConfirm,
  onCancel,
  isConfirming = false,
  children,
}: ConfirmDialogProps) {
  return (
    <Modal onClose={onCancel}>
      <div className="flex flex-col items-center text-center">
        <div className="flex h-10 w-10 items-center justify-center rounded-full bg-red-50 text-red-600">
          <AlertIcon />
        </div>
        <h2 className="mt-4 text-lg font-semibold text-slate-900">{title}</h2>
        <p className="mt-2 text-sm text-slate-500">{description}</p>
        {children && <div className="mt-4 w-full text-left">{children}</div>}

        <div className="mt-6 flex w-full gap-3">
          <button
            type="button"
            onClick={onCancel}
            className="h-10 flex-1 rounded-lg border border-slate-200 px-4 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={isConfirming}
            className="h-10 flex-1 rounded-lg bg-danger px-4 text-sm font-medium text-white transition-colors hover:bg-danger-hover disabled:opacity-50"
          >
            {confirmLabel}
          </button>
        </div>
      </div>
    </Modal>
  )
}
