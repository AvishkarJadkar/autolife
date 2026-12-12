"use client";

import { Check, ChevronsUpDown, Globe } from "lucide-react";
import { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { allTimezones, browserTimezone, canonicalTimezone, utcOffsetLabel } from "@/lib/time";
import { cn } from "@/lib/utils";

export function TimezoneSelect({
  id,
  value,
  onChange,
}: {
  id?: string;
  value: string;
  onChange: (tz: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const zones = useMemo(() => {
    const now = new Date();
    return allTimezones().map((tz) => ({
      tz,
      label: tz.replaceAll("_", " "),
      offset: utcOffsetLabel(tz, now),
    }));
  }, []);
  const detected = browserTimezone();
  const current = canonicalTimezone(value);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          id={id}
          variant="outline"
          role="combobox"
          aria-expanded={open}
          className="h-9 w-full justify-between font-normal"
        >
          <span className="flex min-w-0 items-center gap-2">
            <Globe className="text-muted-foreground" />
            <span className="truncate">{current.replaceAll("_", " ")}</span>
            <span className="text-muted-foreground text-xs">{utcOffsetLabel(value)}</span>
          </span>
          <ChevronsUpDown className="text-muted-foreground" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-(--radix-popover-trigger-width) p-0" align="start">
        <Command>
          <CommandInput placeholder="Search city or region…" />
          <CommandList className="max-h-72">
            <CommandEmpty>No timezone found.</CommandEmpty>
            {detected !== current && (
              <CommandGroup heading="Detected">
                <CommandItem
                  value={`detected ${detected}`}
                  onSelect={() => {
                    onChange(detected);
                    setOpen(false);
                  }}
                >
                  {detected.replaceAll("_", " ")}
                  <span className="text-muted-foreground ml-auto text-xs">
                    {utcOffsetLabel(detected)}
                  </span>
                </CommandItem>
              </CommandGroup>
            )}
            <CommandGroup heading="All timezones">
              {zones.map((z) => (
                <CommandItem
                  key={z.tz}
                  value={`${z.label} ${z.offset}`}
                  onSelect={() => {
                    onChange(z.tz);
                    setOpen(false);
                  }}
                >
                  <Check className={cn("size-4", current === z.tz ? "opacity-100" : "opacity-0")} />
                  {z.label}
                  <span className="text-muted-foreground ml-auto text-xs">{z.offset}</span>
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
