import type { Role } from "../../types";
import { SchoolIcon, UsersIcon, ShieldIcon } from "./Icons";

export interface HeaderProps {
  role: Role;
  onLogout: () => void;
}

/**
 * Navigation Header for the Parent Portal (matching FeeEase-Kindstep design).
 * Role is locked to the authenticated account rather than toggleable.
 */
export function Header({ role, onLogout }: HeaderProps) {
  return (
    <header
      className="sticky top-0 z-30 h-16 border-b border-[#e6e8ea] bg-white/85 px-4 backdrop-blur sm:px-6"
      role="banner"
    >
      <div className="mx-auto flex h-full max-w-[1120px] items-center justify-between gap-2 sm:gap-4">
        {/* Left: Brand Logo */}
        <div className="flex min-w-0 shrink-0 items-center gap-2.5">
          <span className="grid size-8 shrink-0 place-items-center rounded-[8px] bg-[#167e4b] text-white">
            <SchoolIcon className="size-[18px]" />
          </span>
          <span className="text-[19px] font-semibold leading-none tracking-[-0.02em] text-[#161618]">
            FeeEase
          </span>
          <span className="hidden items-center whitespace-nowrap rounded-full border border-[#e6e8ea] bg-[#fafafa] px-2.5 py-0.5 text-xs font-medium text-[#707070] sm:inline-flex">
            Kashmir Academic
          </span>
        </div>

        {/* Right: Locked Role + Sign Out */}
        <div className="flex shrink-0 items-center gap-2 sm:gap-2.5">
          <nav
            className="hidden h-8 items-center gap-1.5 rounded-full border border-[#e6e8ea] bg-[#fafafa] px-3 sm:inline-flex"
            aria-label="Portal Navigation"
          >
            {role === "parent" ? (
              <>
                <UsersIcon className="size-3.5 shrink-0 text-[#525252]" />
                <span className="whitespace-nowrap text-xs font-medium text-[#525252]">
                  Parent Portal
                </span>
              </>
            ) : (
              <>
                <ShieldIcon className="size-3.5 shrink-0 text-[#525252]" />
                <span className="whitespace-nowrap text-xs font-medium text-[#525252]">
                  Admin Office
                </span>
              </>
            )}
          </nav>
          <button
            type="button"
            className="inline-flex h-8 shrink-0 cursor-pointer items-center justify-center whitespace-nowrap rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-[13px] font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors duration-150 hover:bg-[#fafafa] focus-visible:outline-[#161618]"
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
