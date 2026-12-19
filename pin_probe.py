print("Available architecture API methods:")

for name in sorted(dir(ctx)):

    if not name.startswith("_"):
        print(name)