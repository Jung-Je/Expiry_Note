import { useEffect, type ReactNode } from 'react'

interface ModalProps {
  onClose: () => void
  children: ReactNode
}

/**
 * 배경 오버레이 + 가운데 카드. ESC나 배경 클릭으로 닫힌다. 내용이 길면 카드 안에서 스크롤된다.
 *
 * 포털 없이 연 자리에 그려져서 부모의 글자 정렬을 물려받는다(예: 회원 상세의 오른쪽 정렬 칸).
 * 그래서 카드에서 text-left로 되돌린다.
 */
export function Modal({ onClose, children }: ModalProps) {
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        onClose()
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [onClose])

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        onClick={(event) => event.stopPropagation()}
        className="max-h-[85vh] w-full max-w-sm overflow-y-auto rounded-2xl text-left border border-slate-200 bg-surface p-6 shadow-[0_8px_24px_rgba(31,29,26,0.08)]"
      >
        {children}
      </div>
    </div>
  )
}
