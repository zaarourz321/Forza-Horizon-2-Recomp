"""Apply per-swapchain-image presentation synchronization to the private SDK."""
from pathlib import Path


def once(text, a, b):
    if text.count(a) != 1:
        raise RuntimeError('Unrecognized presenter context: '+a[:48])
    return text.replace(a, b)


def section(text, left, right, value=''):
    i = text.index(left)
    j = text.index(right, i)
    return once(text, text[i:j], value)


def upgrade():
    h = Path('sdk/include/rex/ui/vulkan/presenter.h')
    cc = Path('sdk/src/ui/vulkan/vulkan_presenter.cpp')
    head = first = h.read_text(encoding='utf-8-sig')
    src = second = cc.read_text(encoding='utf-8-sig')
    if 'VkSemaphore ready_for_present' not in head:
        head = once(head, '      VkSemaphore present_semaphore() const { return present_semaphore_; }\n', '')
        head = once(head, '      VkSemaphore present_semaphore_ = VK_NULL_HANDLE;\n', '')
        head = once(head, 'Replaces both semaphores with new ones.', 'Replaces the acquisition semaphore.')
        head = once(head, '      VkImageView image_view;\n      VkFramebuffer framebuffer;\n    };',
                    '''      VkImageView image_view;
      VkFramebuffer framebuffer;
      // A submission fence does not retire the presentation engine's wait.
      VkSemaphore ready_for_present = VK_NULL_HANDLE;
    };''')
        head = once(head, '    std::vector<SwapchainFramebuffer> swapchain_framebuffers;',
                    '''    std::vector<SwapchainFramebuffer> swapchain_framebuffers;
    uint32_t present_queues_used = 0;''')

    if 'VkSemaphore present_semaphore = paint_submission.present_semaphore();' in src:
        src = section(src, '  if (present_semaphore_ != VK_NULL_HANDLE) {', '  if (acquire_semaphore_ != VK_NULL_HANDLE) {')
        src = section(src, '  VkSemaphore nuevo_present = VK_NULL_HANDLE;', '  return true;\n}',
                      '''  if (dfn.vkCreateSemaphore(device, &semaphore_create_info, nullptr, &nuevo_acquire) != VK_SUCCESS)
    return false;
  dfn.vkDestroySemaphore(device, acquire_semaphore_, nullptr);
  acquire_semaphore_ = nuevo_acquire;
''')
        src = section(src, '  if (dfn.vkCreateSemaphore(device, &semaphore_create_info, nullptr, &present_semaphore_)',
                      '  // Acquire fence for')
        src = once(src, '    paint_context_.swapchain_framebuffers.emplace_back(image_view, framebuffer);',
                   '''    paint_context_.swapchain_framebuffers.emplace_back(image_view, framebuffer);
    VkSemaphoreCreateInfo signal_info{};
    signal_info.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO;
    VkSemaphore ready = VK_NULL_HANDLE;
    if (dfn.vkCreateSemaphore(device, &signal_info, nullptr, &ready) != VK_SUCCESS) {
      REXLOG_ERROR("VulkanPresenter: unable to allocate per-image present semaphore");
      paint_context_.DestroySwapchainAndVulkanSurface();
      return SurfacePaintConnectResult::kFailure;
    }
    paint_context_.swapchain_framebuffers.back().ready_for_present = ready;''')
        src = once(src, '  VkSemaphore present_semaphore = paint_submission.present_semaphore();',
                   '''  // Reacquiring this image and waiting on acquisition orders its previous
  // presentation wait before the next signal, even for non-FIFO image order.
  VkSemaphore present_semaphore =
      paint_context_.swapchain_framebuffers[swapchain_image_index].ready_for_present;''')
        src = once(src, '    present_result = dfn.vkQueuePresentKHR(queue_acquisition.queue(), &present_info);',
                   '''    paint_context_.present_queues_used |= 1u << present_queue;
    present_result = dfn.vkQueuePresentKHR(queue_acquisition.queue(), &present_info);''')
        src = once(src, '  for (const SwapchainFramebuffer& framebuffer : swapchain_framebuffers) {',
                   '''  // Only on retirement. No queue drain on the frame path.
  if (present_queue_family != UINT32_MAX) {
    for (uint32_t q = 0; q < 2; ++q) {
      if (!(present_queues_used & (1u << q))) continue;
      const VulkanDevice::Queue::Acquisition a = vulkan_device->AcquireQueue(present_queue_family, q);
      dfn.vkQueueWaitIdle(a.queue());
    }
  }
  present_queues_used = 0;
  for (const SwapchainFramebuffer& framebuffer : swapchain_framebuffers) {
    if (framebuffer.ready_for_present != VK_NULL_HANDLE)
      dfn.vkDestroySemaphore(device, framebuffer.ready_for_present, nullptr);''')
        src = once(src, '  VkSwapchainKHR old_swapchain = PrepareForSwapchainRetirement();\n', '')
        src = once(src, 'void VulkanPresenter::PaintContext::DestroySwapchainAndVulkanSurface() {',
                   '''void VulkanPresenter::PaintContext::DestroySwapchainAndVulkanSurface() {
  VkSwapchainKHR old_swapchain = PrepareForSwapchainRetirement();''')

    if 'FH2FrameAccepted(real_sequence' in src and 'fh2vk::onPresented' not in src:
        src = once(src,'#include <fh2_loading.h>','#include <fh2_loading.h>\n#include <fh2_native.h>')
        src = once(src,'  // The mode with its name. The whole frame pacing',
                   '  fh2vk::onSwapchain();\n  // The mode with its name. The whole frame pacing')
        src = once(src,'    FH2FrameAccepted(real_sequence,',
                   '    fh2vk::onPresented();\n    FH2FrameAccepted(real_sequence,')
    if ('swapchain_framebuffers[swapchain_image_index].ready_for_present' not in src
            or 'VkSemaphore ready_for_present' not in head or 'present_semaphore_' in src):
        raise ValueError('Inconsistent presentation synchronization')
    for file, old, new in ((h, first, head), (cc, second, src)):
        if old != new:
            file.write_bytes(new.encode('utf-8'))


if __name__ == '__main__':
    upgrade()
