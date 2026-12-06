class QObject:
    def __init__(self, *args, **kwargs):
        pass


class QDir:
    @staticmethod
    def currentPath():
        return "."


class Qt:
    WindowMinimized = 0x00000002
    WindowActive = 0x00000008
