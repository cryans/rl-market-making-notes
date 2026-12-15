class SortedDict(dict):
    def keys(self):
        return sorted(dict.keys(self))
