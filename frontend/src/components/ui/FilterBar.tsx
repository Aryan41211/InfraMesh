import { Search, Clear } from 'lucide-react';

interface FilterBarProps {
  searchValue: string;
  onSearchChange: (value: string) => void;
  filterValue: string;
  onFilterChange: (value: string) => void;
  filterOptions: { label: string; value: string }[];
  onClearFilters: () => void;
  filterLabel?: string;
  searchPlaceholder?: string;
  // Optional count display — only rendered when all three are provided.
  filteredCount?: number;
  totalCount?: number;
  itemLabel?: string;
}

export function FilterBar({
  searchValue,
  onSearchChange,
  filterValue,
  onFilterChange,
  filterOptions,
  onClearFilters,
  filterLabel = 'Filter',
  searchPlaceholder = 'Search…',
  filteredCount,
  totalCount,
  itemLabel,
}: FilterBarProps) {
  return (
    <div className="bg-white border border-slate-200 rounded-xl shadow-card p-6 mb-6">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="relative">
          <Search aria-hidden="true" className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="text"
            placeholder={searchPlaceholder}
            value={searchValue}
            onChange={(e) => onSearchChange(e.target.value)}
            className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent text-sm"
          />
        </div>
        <div>
          <label className="form-label block text-sm font-medium text-slate-900 mb-1.5">
            {filterLabel}
          </label>
          <select
            value={filterValue}
            onChange={(e) => onFilterChange(e.target.value)}
            className="form-select w-full px-3 py-2 rounded-lg border border-slate-300 bg-white text-slate-900 focus:border-primary-600 focus:ring-1 focus:ring-primary-600 appearance-none cursor-pointer"
          >
            <option value="">All {filterLabel}</option>
            {filterOptions.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label.charAt(0).toUpperCase() + o.label.slice(1)}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-end">
          <button
            onClick={onClearFilters}
            className="btn btn-ghost btn-sm"
          >
            <Clear aria-hidden="true" className="w-4 h-4 mr-1" /> Clear filters
          </button>
        </div>
      </div>
      {filteredCount !== undefined && totalCount !== undefined && itemLabel !== undefined && (
        <div className="mt-4">
          <p className="text-sm text-slate-500">
            {filteredCount} of {totalCount} {itemLabel}
          </p>
        </div>
      )}
    </div>
  );
}

// Derived props for count display - passed separately to keep component pure
interface FilterBarWithCountProps extends Omit<FilterBarProps, 'searchValue' | 'filterValue'> {
  filteredCount: number;
  totalCount: number;
  itemLabel: string;
}

export function FilterBarWithCount(props: FilterBarWithCountProps) {
  return <FilterBar {...props} />;
}

export default FilterBar;
