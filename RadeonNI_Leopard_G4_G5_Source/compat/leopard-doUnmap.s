
	.text
	.align 2
	.globl __ZN25IOGeneralMemoryDescriptor7doUnmapEP8ipc_portjm
__ZN25IOGeneralMemoryDescriptor7doUnmapEP8ipc_portjm:
	lis r12,hi16(__ZN25IOGeneralMemoryDescriptor7doUnmapEP7_vm_mapjm)
	ori r12,r12,lo16(__ZN25IOGeneralMemoryDescriptor7doUnmapEP7_vm_mapjm)
	mtctr r12
	bctr
