"""A new file is discovered automatically. Each variant gets its own Luau VM."""
for action, initial, enabled in (("on", "off", "false"), ("off", "on", "true")):
    verify(f"extension / traffic permissions / {action}", traffic + f"""
commands.synctraffic(0, {{"{initial}"}})
table.clear(records)
commands.synctraffic(1, {{"{action}"}})
commands.synctraffic(0, {{}})
assert(count("enabled={enabled}") == 1)
assert(edits == 0 and density == 0.30)
admin = true
commands.synctraffic(1, {{"{action}"}})
commands.synctraffic(0, {{}})
assert(count("enabled={enabled}") == 1 and count("enabled=") == 2)
""")

