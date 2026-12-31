import type { Role } from "../../types";
import { SchoolIcon, UsersIcon, ShieldIcon } from "./Icons";

export interface HeaderProps {
  role: Role;
  onLogout: () => void;
}

/**
 * Modern Emerald & Gold Navigation Header
 * Updated to lock the UI to the actual role logged in, rather than allowing a fake manual toggle!
 */
export function Header({ role, onLogout }: HeaderProps) {
  return (
    <header
      className="sticky top-0 z-[100] border-b border-card-border bg-white/86 px-6 py-[0.85rem] shadow-header backdrop-blur-[10px] backdrop-saturate-[1.4] max-[680px]:px-4 max-[680px]:py-3"
      role="banner"
    >
      <div className="mx-auto flex max-w-[1240px] items-center justify-between gap-4 max-[480px]:flex-col max-[480px]:items-stretch max-[480px]:gap-3">
        {/* Left Corner: Brand Logo */}
        <div className="flex shrink-0 items-center gap-[0.65rem] max-[480px]:justify-center">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-emerald-gradient text-white shadow-brand">
            <SchoolIcon className="size-5" />
          </div>
          <span className="text-[1.25rem] font-extrabold tracking-[-0.03em] text-text-primary">
            Fee<span className="text-emerald-primary">Ease</span>
          </span>
          <span className="inline-flex items-center gap-[0.3rem] whitespace-nowrap rounded-full border border-success-border bg-success-bg px-[0.55rem] py-[0.2rem] text-[0.7rem] font-bold uppercase tracking-[0.04em] text-emerald-dark max-[680px]:hidden">
            Kashmir Academic
          </span>
        </div>

        {/* Right Corner: Shows the locked role instead of buttons */}
        <div className="flex items-center gap-3 max-[600px]:gap-[0.4rem]">
          <nav
            className="flex items-center gap-2 rounded-2xl border border-input-border bg-input-bg px-4 py-2 max-[600px]:px-[0.65rem] max-[600px]:py-[0.45rem] max-[480px]:w-full max-[480px]:justify-center"
            aria-label="Portal Navigation"
          >
            {role === "parent" ? (
              <>
                <UsersIcon className="size-4 shrink-0 text-emerald-primary" />
                <span className="text-[0.9rem] font-semibold text-text-primary">
                  Parent Portal
                </span>
              </>
            ) : (
              <>
                <ShieldIcon className="size-4 shrink-0 text-emerald-primary" />
                <span className="text-[0.9rem] font-semibold text-text-primary">
                  Admin Office
                </span>
              </>
            )}
          </nav>
          <button
            type="button"
            className="inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-2xl border-0 bg-emerald-gradient px-4 py-[0.65rem] font-sans text-[0.85rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:brightness-95 max-[600px]:px-[0.7rem] max-[600px]:py-[0.55rem]"
            onClick={onLogout}
          >
            Sign Out
          </button>
        </div>
      </div>
    </header>
  );
}

export default Header;
