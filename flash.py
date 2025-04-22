#!/usr/bin/python3

from pyboard import Pyboard

import os
import sys
import argparse
import time

#Version of this script
APP_VERSION = "0.0.6_DEV"

#The user code directory. It will be under /flash/[APP_DIR_NAME]
APP_DIR_NAME = "userapp"

#Force to flush the current file each a number of lines. It seems to prevent hanging on flashing.
FLUSH_AFTER_LINES = 5

#File types that are considered as text files, otherwise they'll be treated as binary file.
TEXT_FILES = (".py", ".txt")

#Size of the buffer for binary copy
BINARY_BUFFER_SIZE = 64

#Size of the buffer for reading MCU's file
DUMP_BUFFER_SIZE = 128

if sys.platform.startswith("win"):
    DEFAULT_TERMINAL = "COM3"
else:
    DEFAULT_TERMINAL = "/dev/ttyUSB0"

def printVerbose(message, verbose=False):
    """
    Prints a message when verbose is required
    
    @param message: The message to be printed
    @param verbose: (optional, default=False) Flag to indicate whether print the message or not
    """

    if verbose:
        print(message)


def remoteEval(pybObj, expression):
    """
    Evaluates an expression on the remote device.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param expression: Python expression as a string.
    @returns: Result of the expression as a string.
    """

    return eval(pybObj.eval(expression).decode("ascii"))
    
    
def remotePathIsFile(pybObj, remotePath):
    """
    Checks whether a path of the remote device is a file.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param remotePath: Path to the item to be checked.
    @return: True if the remote path is a file, otherwise False
    @rtype: bool
    """
    
    return remoteEval(pybObj, f"os.stat('{remotePath}')[0]") == 32768

def _execScript(pybObj, script):

    for line in [l for l in script.split('\n') if l.strip() != ""]:
        pybObj.exec(line)

def _doClearMain(pybObj):
    """
    Resets the main.py file of the remote device. Therefore, no code will be executed 
    nor any user module will be available by default on start or reset.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    """

    _execScript(pybObj,"""
f = open('main.py', 'w')
f.write('#Insert your code here...\\n')
f.close()
    """)


def _initMain(pybObj):
    """
    Clears the main.py file but makes the user code on start or reset still available.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    """

    _execScript(pybObj, """
f = open('main.py', 'w')
f.write('#Flashed with flash v{0}.\\n')
f.write('from sys import path\\n')
f.write('path.append(\"/flash/{1}\")\\n')
f.close()
    """.format(APP_VERSION, APP_DIR_NAME))

def _prompt(message, default):
    answer = input(message)
    return answer if answer != "" else default

def clearMain(pybObj):
    """
    Executes the "clear main" option.
    Ask the user for confirmation.
    In case of positive confirmation, it removes the entry point, thus the device won't 
    execute any Python code after start or reset.
    If there is any user module flashed, it remains available.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    """

    answer = _prompt("The entry point will be cleared. Are you sure to proceed? (Y/n): ", "Y")
    if answer and answer.startswith("Y"):        

        isFlashed = remoteEval(pybObj, f"'{APP_DIR_NAME}' in os.listdir('/flash')")
        if isFlashed:
            _initMain(pybObj)
        else:
            _doClearMain(pybObj)        

        print("Done.")
        
    else:
        print("Aborted.")


def _doSetMain(pybObj, entryPoint):
    """
    Sets the entry point function, thus this function will be invoked on device star or reset.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param entryPoint: Path to the main function. The notation is like with Python code,
                       i.e. my_module.my_submodule.my_function
    @type entryPoint: string
    """

    print(f"Setting entry point at '{entryPoint}'")
    modulePath = entryPoint[0:entryPoint.rfind(".")]
    
    _initMain(pybObj)
    _execScript(pybObj, """
f = open('main.py', 'a')
f.write('#This is the entry-point of the user code.\\n')
f.write('import {0}\\n')
f.write('{1}()\\n')
f.close()
    """.format(modulePath, entryPoint))


def setMain(pybObj, entryPoint):
    """
    Executes the "set main" option.
    Ask the user for confirmation.
    In case of positive confirmation, it sets the entry point function, thus this function will
    be invoked on device star or reset.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param entryPoint: Path to the main function. The notation is like with Python code,
                       i.e. my_module.my_submodule.my_function
    @type entryPoint: string
    """

    answer = _prompt("The entry point will be changed. Are you sure to proceed? (Y/n): ", "Y")
    if answer and answer.startswith("Y"):
        _doSetMain(pybObj, entryPoint)
        print("Done.")
        
    else:
        print("Aborted.")


def createDirpath(pybObj, dirpath, verbose):
    """
    Creates a directory path on the device, if this doesn't exist.
    
    @param pybObj:  Interface with the remote device. Must be initialized previously.
    @param dirpath: Directory path. This must be full path (that means, starting with "/")
    @param verbose: Flag to print some information about the process.
    """

    dirpath = dirpath.replace("\\", "/")
    dirnames = dirpath.lstrip("/flash/").split("/")
    parentPath = "/flash"
    
    for dirname in dirnames:
        if dirname != "" and dirname != ".":
            path = f"{parentPath}/{dirname}"
            dirExists = remoteEval(pybObj, f"'{dirname}' in os.listdir('{parentPath}')")
            if not dirExists:
                print(f"Creating directory '{path}'")
                pybObj.exec(f"os.mkdir('{path}')")
            parentPath = path

def _execLineRaw(pybObj, command):

    pybObj.exec_raw_no_follow(command)
    

def flashTextFile(pybObj, localPath, remotePath, flushAfterLines, verbose):
    """
    Copies a file to the remote device in text mode. If the destination path doesn't exist, it will be created.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param localPath: Path to the source file.
    @param remotePath: Path of the destination file. This path must be absolute, 
                       that means starting with "/".
    @param flushAfterLines: Flushes file after some lines.
    @param verbose: Flag to print some information about the process.
    """

    print(f"(text) {localPath} => {remotePath}")
    
    remotePath = remotePath.replace("\\","/")
    dirpath = os.path.dirname(remotePath)
    createDirpath(pybObj, dirpath, verbose)

    f = open(localPath, "r")
    lines = f.readlines()
    f.close()
    
    _execLineRaw(pybObj, f"f = open('{remotePath}', 'w')")
    i = 0
    
    for line in lines[i:]:
        line = line.rstrip()
        i += 1
        printVerbose(f"{i:04d} >{line}", verbose)
        line = line.replace("\'", "\\\'")
        line = line.replace("\"", "\\\"")
        line = line.replace("\\r", "\\\\r")
        line = line.replace("\\n", "\\\\n")
        _execLineRaw(pybObj, f"f.write('{line}\\n')")
            
        if i % flushAfterLines == 0:
            _execLineRaw(pybObj, "f.flush()")
            time.sleep(0.1)
            if not verbose:
                print(".", end="", flush=True)

    _execLineRaw(pybObj, "f.flush()")
    _execLineRaw(pybObj, "f.close()")
    if not verbose:
        print("|")


def flashBinaryFile(pybObj, localPath, remotePath, verbose):
    """
    Copies a file to the remote device in binary mode. If the destination path doesn't exist, it will be created.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param localPath: Path to the source file.
    @param remotePath: Path of the destination file. This path must be absolute, 
                       that means starting with "/".
    @param verbose: Flag to print some information about the process.
    """
    
    print(f"(binary) {localPath} => {remotePath}")
    
    dirpath = os.path.dirname(remotePath)
    createDirpath(pybObj, dirpath, verbose)

    with open(localPath, "rb") as f:
        
        _execLineRaw(pybObj, f"f = open('{remotePath}', 'wb')")
        
        buffer = bytes(f.read(BINARY_BUFFER_SIZE))
        while len(buffer) > 0:                   
            _execLineRaw(pybObj, f"f.write({str(buffer)})")
            _execLineRaw(pybObj, "f.flush()")
            buffer = bytes(f.read(BINARY_BUFFER_SIZE))
            if not verbose:
                print(".", end="", flush=True)
            else:
                print(buffer)
        
        _execLineRaw(pybObj, "f.close()")
        if not verbose:
            print("|")
        f.close()


def eraseDir(pybObj, remotePath, verbose):
    """
    Erases a directory on the remote device. This function is recursive and all contents, 
    files and directories within the target directory will be also erased.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param remotePath: Path of the remote directory. This path must be absolute, 
                       that means starting with "/".
    @param verbose: Flag to print some information about the process.
    """

    itemNames = remoteEval(pybObj,f"os.listdir('{remotePath}')")
    for itemName in itemNames:
        itemPath = f"{remotePath}/{itemName}"
        if remotePathIsFile(pybObj, itemPath):
            print(f"Deleting file '{itemPath}'")
            pybObj.exec(f"os.remove('{itemPath}')")
        else:
            eraseDir(pybObj, itemPath, verbose)
    
    print(f"Deleting directory '{remotePath}'")
    pybObj.exec(f"os.rmdir('{remotePath}')")
    

def flashDir(pybObj, localPath, remotePath, forceBinary, flushAfterLines, verbose):
    """
    Copies a directory on the remote device. This function is recursive and all contents, 
    files and directories within the target directory will be copied too, but files with the 
    pattern '*.pyc' and directories '__pycache__', which are ignored, thus they won't be copied.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param localPath: Path to the source directory.
    @param remotePath: Path of the remote directory. This path must be absolute, 
                       that means starting with "/".
    @forceBinary: Forces files to be copied in binary mode
    @flushAfterLines: Flushes text files after some lines. It is ignored for binary files.
    @param verbose: Flag to print some information about the process.
    """

    for itemName in os.listdir(localPath):
        itemLocalPath = f"{localPath}/{itemName}"
        itemRemotePath = f"{remotePath}/{itemName}"
        if os.path.isfile(itemLocalPath) and not itemName.endswith(".pyc"):
            if not forceBinary and itemName.endswith(TEXT_FILES):
                flashTextFile(pybObj, itemLocalPath, itemRemotePath, flushAfterLines, verbose)
            else:
                flashBinaryFile(pybObj, itemLocalPath, itemRemotePath, verbose)
        elif os.path.isdir(itemLocalPath) and itemName != "__pycache__":
            flashDir(pybObj, itemLocalPath, itemRemotePath, forceBinary, flushAfterLines, verbose)
        else:
            printVerbose(f"Item '{itemLocalPath}' ignored", verbose)
            

def flash(pybObj, localPath, remotePath, erase, forceBinary, flushAfterLines, verbose):
    """
    Executes the flash functionality.
    Ask the user for confirmation.
    In case of positive confirmation, copies a single file or a directory recursively to the 
    remote device. Already flashed contents can be preserved or erased as desired.
    
    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param remotePath: Path where the code will be copied within.
    @param localPath: Path to the source file or directory.
    @param erase: Flag to preserve or erase already flashed contents.
    @param forceBinary: Forces files to be copied in binary mode
    @param flushAfterLines: Flushes text files after some lines. It is ignored for binary files.
    @param verbose: Flag to print some information about the process.
    """

    answer = _prompt("The contents of MCU will be changed. Are you sure to proceed? (Y/n): ", "Y")
    if answer and answer.startswith("Y"):

        if erase:
            _doEraseAll(pybObj, verbose)

        if os.path.isfile(localPath):
            filename = localPath.split("/")[-1]
            fullRemotePath = f"/flash/{APP_DIR_NAME}/{remotePath}/{filename}"
            if not forceBinary and filename.endswith(TEXT_FILES):
                flashTextFile(pybObj, localPath, fullRemotePath, flushAfterLines, verbose)
            else:
                flashBinaryFile(pybObj, localPath, fullRemotePath, verbose)
        else:
            dirname = localPath.rstrip("/").split("/")[-1]
            dirname = f"/{dirname}" if dirname != "." else ""
            fullRemotePath = f"/flash/{APP_DIR_NAME}/{remotePath}{dirname}"
            flashDir(pybObj, localPath, fullRemotePath, forceBinary, flushAfterLines, verbose)

        print(f"Done. User code is available under the '{APP_DIR_NAME}' directory.")
        
    else:
        print("Aborted.")


def _doEraseAll(pybObj, verbose):
    """
    Erases all user code on the remote device.

    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param verbose: Flag to print some information about the process.
    """

    existModules = remoteEval(pybObj, f"'flash' in os.listdir('/') and '{APP_DIR_NAME}' in os.listdir('/flash')")
    if existModules:
        eraseDir(pybObj, f"/flash/{APP_DIR_NAME}", verbose)


def eraseAll(pybObj, verbose):
    """
    Executes the "erase" option.
    Ask the user for confirmation.
    In case of positive confirmation, it erases all user code on the remote device.

    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param verbose: Flag to print some information about the process.
    """

    existModules = remoteEval(pybObj, f"'flash' in os.listdir('/') and '{APP_DIR_NAME}' in os.listdir('/flash')")
    if existModules:
        answer = _prompt("The user code will be erased. Are you sure to proceed? (Y/n): ", "Y")
        if answer and answer.startswith("Y"):
            _doEraseAll(pybObj, verbose)
            _doClearMain(pybObj)
            print("Done.")
        else:
            print("Aborted.")
    else:
        print("The device has no user code flashed. Aborting.")

def listDirectory(pybObj, dirPath):
    """
    List the content of a directory
    @param pybObj: Interface with the remote device. Must be initialized previously.
    @param dirPath: path of the directory
    @return: list of the content of the directory
    """
    for item in remoteEval(pybObj, f"os.listdir('{dirPath}')"):
        print(item)

def dumpFile(pybObj, filePath):

    pybObj.exec(f"file = open('{filePath}', 'r')")
    try:
        while True:
            buffer = pybObj.eval(f"file.read({DUMP_BUFFER_SIZE})")
            print(buffer.decode("utf-8"), end="")
            if len(buffer) == 0:
                break
        print()
    finally:
        pybObj.exec("file.close()")


def main():

    parser = argparse.ArgumentParser(prog="flash", description="Manages the flash storage of a MCU with Micropython.")
    # parser.add_argument("-a", "--add", action="store_true", dest="addmodules",
    #               help="keeps already flashed code in the mcu. otherwise, they will be deleted before flashing.")
    parser.add_argument("-b", "--binary", action="store_true", dest="forceBinary", help="Forces all files to be copied in binary mode.")
    parser.add_argument("-d", "--device", metavar="DEVICE", default=DEFAULT_TERMINAL,
                    help=f"(default='{DEFAULT_TERMINAL}') The serial terminal or IP address where the MCU is attached to.")
    parser.add_argument("-e", "--erase", action="store_true", help="Erases all user's Python code.")
    parser.add_argument("-l", "--lines", metavar="NUMBER", dest="flushAfterLines", default=FLUSH_AFTER_LINES, type=int,
                    help=f"(default={FLUSH_AFTER_LINES}) Flushes text files after NUMBER lines. Ignored for binary files.")
    parser.add_argument("-m", "--main", metavar="FUNCTION",
                    help="The passed function will be executed on start or reset, usually the 'main' function. The Python's module notation is used, i.e. myapp.mymodule.myentrypoint. This function can not have any argument.")
    parser.add_argument("-n", "--nomain", action="store_true", dest="noMain",
                    help="Clear the entry point (main function) but sets path. Therefore the device executes no action after start or reset.")
    parser.add_argument("-p", "--remotepath", metavar="REMOTE_PATH", default="",
                    help="The code will be copied into the given path.")
    parser.add_argument("-v", "--verbose", action="store_true",
                    help="Show more information about the flashing process.")
    parser.add_argument("--version", action="version", version=f"%(prog)s v{APP_VERSION}")
    parser.add_argument("path", metavar="LOCAL_PATH", nargs="?",
                    help="Application root path. All files and directories within this path will be flashed.")
    parser.add_argument("--list", metavar="REMOTE_DIR_PATH", default="",
                        help="List content of a directory")
    parser.add_argument("--dump_file", metavar="REMOTE_FILE_PATH", default="",
                        help="Dump the content of a file")

    args = parser.parse_args()

    #check args
    errors = False

    if not args.erase and not args.path and not args.noMain and not args.main and not args.list and not args.dump_file:
        print("Arguments missed.\n")
        errors = True

    if args.path and not os.path.exists(args.path):
        print(f"Path '{args.path}' not found.")
        errors = True
        
    if not sys.platform.startswith("win") and not os.path.exists(args.device):
        print(f"Device '{args.device}' not found.")
        errors = True
    
    if not errors:
        #proceed
        pyb = Pyboard(args.device)
        pyb.enter_raw_repl()
        try:
            pyb.exec("import os")
            pyb.exec("import utime")
            
            if args.path:
                flash(pyb, args.path, args.remotepath, args.erase, args.forceBinary, args.flushAfterLines, args.verbose)
                
                if args.main:
                    _doSetMain(pyb, args.main)
                elif args.noMain:
                    _initMain(pyb)
                    print("Entry point cleared.")
                    
            elif args.erase:
                eraseAll(pyb, args.verbose)
            
            elif args.noMain:
                clearMain(pyb)
                
            elif args.main:
                setMain(pyb, args.main)

            elif args.list:
                listDirectory(pyb, args.list)

            elif args.dump_file:
                dumpFile(pyb, args.dump_file)

        finally:
            pyb.exit_raw_repl()
            pyb.close()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
