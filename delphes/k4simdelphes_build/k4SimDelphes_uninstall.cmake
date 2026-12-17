if(NOT EXISTS "/ceph/salshamaily/haa4K_FCCee/k4simdelphes_build/install_manifest.txt")
    message(FATAL_ERROR "Cannot find install manifest: /ceph/salshamaily/haa4K_FCCee/k4simdelphes_build/install_manifest.txt")
endif()

file(READ "/ceph/salshamaily/haa4K_FCCee/k4simdelphes_build/install_manifest.txt" files)
string(REGEX REPLACE "\n" ";" files "${files}")
foreach(file ${files})
    message(STATUS "Uninstalling $ENV{DESTDIR}${file}")
    if(IS_SYMLINK "$ENV{DESTDIR}${file}" OR EXISTS "$ENV{DESTDIR}${file}")
        exec_program(
            "/cvmfs/sw.hsf.org/key4hep/releases/2024-10-03/x86_64-almalinux9-gcc14.2.0-opt/cmake/3.30.2-wpukto/bin/cmake" ARGS "-E remove \"$ENV{DESTDIR}${file}\""
            OUTPUT_VARIABLE rm_out
            RETURN_VALUE rm_retval
            )
        if(NOT "${rm_retval}" STREQUAL 0)
            message(FATAL_ERROR "Problem when removing $ENV{DESTDIR}${file}")
        endif()
    else()
        message(STATUS "File $ENV{DESTDIR}${file} does not exist.")
    endif()
endforeach()
